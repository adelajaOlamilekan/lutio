# import asyncio
# import json
# import uuid
# import os
# import boto3
# import subprocess
# import tempfile, shutil, time
# from typing import Any, Dict
# from aio_pika import connect_robust, IncomingMessage
# from sqlmodel import Session, select

# from app.core.config import settings
# from app.models import ChamberProvisionJob
# # from app.core.enums.job import JobStatus
# from app.api.deps import SessionDep
# from app.core.queue.rabbitmq import rabbitmq
# from app.core.db import engine

# ssm = boto3.client("ssm", region_name=settings.AWS_REGION)

# def run(cmd: list[str], cwd: str) -> str:
#     p = subprocess.run(cmd, cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
#     if p.returncode != 0:
#         raise RuntimeError(f"Command failed ({p.returncode}): {' '.join(cmd)}\n{p.stdout}")
#     return p.stdout

# def tf_init(module_dir: str, state_key: str) -> None:
#     if settings.TFSTATE_BUCKET and settings.TFLOCK_TABLE:
#         run([
#             "terraform", "init", "-input=false",
#             "-migrate-state","-force-copy",
#             "-backend-config", f"bucket={settings.TFSTATE_BUCKET}",
#             "-backend-config", f"key={state_key}",
#              "-backend-config", f"region={settings.TFSTATE_REGION}",
#             "-backend-config", f"dynamodb_table={settings.TFLOCK_TABLE}",
#         ], cwd=module_dir)
#     else:
#         run(["terraform", "init", "-input=false"], cwd=module_dir)

# def terraform_apply(university_name: str, classroom_name: str, classroom_size: int, state_key: str) -> Dict[str, Any]:
#     if not settings.DEFAULT_SUBNET_ID or not settings.DEFAULT_SG_IDS:
#         raise RuntimeError("DEFAULT_SUBNET_ID and DEFAULT_SG_IDS must be set.")
#     sg_ids = [x.strip() for x in settings.DEFAULT_SG_IDS.split(", ") if x.strip()]
#     if not sg_ids:
#         raise RuntimeError("DEFAULT_SG_IDS is empty/invalid.")
#     workdir = tempfile.mkdtemp(prefix="tf-chamber-")
#     try:
#         shutil.copytree(settings.TERRAFORM_MODULE_DIR, os.path.join(workdir, "module"), dirs_exist_ok=True)
#         module_dir = os.path.join(workdir, "module")

#         instance_name = f"{university_name}_{classroom_name}"
#         tfvars = {
#             "aws_region": settings.AWS_REGION,
#             "instance_type": settings.DEFAULT_INSTANCE_TYPE,
#             "instance_name": instance_name,
#             "university_name": university_name,
#             "classroom_name": classroom_name,
#             "classroom_size": classroom_size,
#             "subnet_id": settings.DEFAULT_SUBNET_ID,
#             "security_group_ids": sg_ids,
#         }

#         with open(os.path.join(module_dir, "terraform.tfvars.json"), "w", encoding="utf-8") as f:
#             json.dump(tfvars, f)
        
#         tf_init(module_dir, state_key)
#         run(["terraform", "apply", "-auto-approve", "-input=false"], cwd=module_dir)

#         outputs = json.loads(run(["terraform", "output", "-json"], cwd=module_dir))

#         return {
#             "instance_id": outputs["instance_id"]["value"],
#             "private_ip": outputs["private_ip"]["value"],
#         }
#     finally:
#         shutil.rmtree(workdir, ignore_errors=True)

# def wait_for_ssm(instance_id: str, timeout: int = 600) -> None:
#     start = time.time()
#     while time.time() - start < timeout:
#         resp = ssm.describe_instance_information(
#             Filters=[{"Key": "InstanceIds", "Values": [instance_id]}]
#         )
#         infos = resp.get("InstanceInformationList", [])
#         if infos and infos[0].get("PingStatus") == "Online":
#             return
#         time.sleep(10)
#     raise RuntimeError(f"Instance {instance_id} did not become SSM Online within {timeout}s")

# def ssm_run(instance_id: str, commands: list[str], comment: str) -> str:
#     resp = ssm.send_command(
#         InstanceIds=[instance_id],
#         DocumentName="AWS-RunShellScript",
#         Comment=comment,
#         Parameters={"commands": commands},
#     )
#     cmd_id = resp["Command"]["CommandId"]

#     while True:
#         inv = ssm.get_command_invocation(CommandId=cmd_id, InstanceId=instance_id)
#         status = inv["Status"]
#         if status in ("Success", "Failed", "Cancelled", "TimedOut"):
#             if status != "Success":
#                 raise RuntimeError(f"SSM command failed: {status}\n{inv.get('StandardErrorContent','')}\n{inv.get('StandardOutputContent','')}")
#             return inv.get("StandardOutputContent", "")
#         time.sleep(5)

# def provision_instance_with_ssm(instance_id: str) -> None:
#     commands = [
#         # Fail fast, log everything
#         "set -euxo pipefail",

#         # Ensure non-interactive apt
#         "export DEBIAN_FRONTEND=noninteractive",

#         # Update package index
#         "apt-get update -y",

#         # Basic tooling
#         "apt-get install -y ca-certificates curl gnupg lsb-release",

#         # Install Docker (Ubuntu repo version is fine for this use case)
#         "apt-get install -y docker.io",

#         # Enable + start Docker
#         "systemctl enable docker",
#         "systemctl start docker",

#         # Allow ubuntu user to run docker (optional but practical)
#         "usermod -aG docker ubuntu || true",

#         # Install Docker Compose v2 plugin
#         "apt-get install -y docker-compose-plugin",

#         # Verify installs (useful for debugging in SSM logs)
#         "docker --version",
#         "docker compose version",

#         # Create directory for Guacamole stack
#         "mkdir -p /opt/guacamole",
#         "chmod 755 /opt/guacamole",
#     ]

#     ssm_run(instance_id, commands, comment="Install Docker + Guacamole + code-server")

# def resolve_names(job: ChamberProvisionJob) -> tuple[str, str]:
#     # Replace with DB lookups for real names.
#     return f"uni-{job.university_name}", f"classroom-{job.classroom_name}"

# def handle_job(job_id: str) -> None:
#     with Session(engine) as session:
#         job = session.get(ChamberProvisionJob, job_id)
#         if not job:
#             raise RuntimeError(f"Job not found: {job_id}")

#         if hasattr(job, "status"):
#             job.status = JobStatus.RUNNING
#             session.add(job)
#             session.commit()

#         uni_name, classroom_name = resolve_names(job)

#         # Idempotent state per uni/classroom
#         state_key = f"classrooms/{job.university_name}/{job.classroom_name}/terraform.tfstate"

#         tf_out = terraform_apply(
#             university_name=uni_name,
#             classroom_name=classroom_name,
#             classroom_size=int(getattr(job, "classroom_size", 0) or 0),
#             state_key=state_key,
#         )

#         instance_id = tf_out["instance_id"]
#         private_ip = tf_out["private_ip"]

#         # Wait for SSM
#         wait_for_ssm(instance_id)

#         # Configure machine via SSM
#         provision_instance_with_ssm(instance_id)

#         # Persist results
#         if hasattr(job, "instance_id"):
#             job.instance_id = instance_id
#         if hasattr(job, "private_ip"):
#             job.private_ip = private_ip
#         if hasattr(job, "status"):
#             job.status = JobStatus.SUCCEEDED

#         session.add(job)
#         session.commit()

# async def on_message(message: IncomingMessage) -> None:
#     async with message.process(requeue=False):
#         payload = json.loads(message.body.decode("utf-8"))
#         job_id = payload["job_id"]

#         # await message.ack()
#         # Call your existing logic here (make it async or run sync code in a thread)
#         # await handle_job(job_id)
#         handle_job(job_id)  # if handle_job is sync


# async def main():
#     while True:
#         try:
#             await rabbitmq.connect()
#             break
#         except Exception as e:
#             # print(f"RabbitMQ connect failed; retrying in 2s: {e}")
#             await asyncio.sleep(2)

#     # print("Connected to RabbitMQ. Starting consume...")
#     await rabbitmq.consume(on_message)  # or your consume loop


# if __name__ == "__main__":
#     asyncio.run(main())

# # async def handle_message(message: IncomingMessage)->None:
# #     async with message.process(requeue=False):
# #         payload = json.loads(message.body.decode())
# #         job_id = uuid.UUID(payload["job_id"])

# #         session: Session = SessionDep
# #         job = session.get(ChamberProvisionJob, job_id)
# #         if not job:
# #             return
        
# #         job.status = JobStatus.RUNNING
# #         session.add(job)
# #         session.commit()

# #         try:
# #             pass
# #         except Exception as e:
# #             job.status = JobStatus.FAILED
# #             job.error = str(e)
# #             session.add(job)
# #             session.commit()