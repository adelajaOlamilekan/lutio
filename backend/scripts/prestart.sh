# #!/bin/sh
# set -e
# set -x

# cd /app/backend

# python app/backend_pre_start.py
# alembic -c /app/backend/alembic.ini upgrade head
# python app/initial_data.py

#!/bin/sh
set -e
set -x

cd /app/backend

python app/backend_pre_start.py
alembic -c /app/backend/alembic.ini upgrade head
python app/initial_data.py