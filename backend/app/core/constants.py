ALPHABET = ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"  
PAGE_LIMIT = 20

ALLOWED_EXT = {"pdf", "doc", "docx"}
ALLOWED_MIME = {
    "application/pdf",
    "application/msword",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
}

DOCUMENT_LINK_EXPIRY_TIME = 604800
NOTIFICATION_REDIS_KEY = "user_notifications"