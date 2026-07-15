import os

IP = os.environ.get("SERVER_HOST", "127.0.0.1")
PORT = int(os.environ.get("SERVER_PORT", "9876"))

ALLOWED_OPERATIONS_BYSTANDER = {
    "random",
    "join_room",
    "get_room",
    "create_room",
    "status",
    "get_dashboard",
}
ALLOWED_OPERATIONS_COMMON = {
    "open_eyes",
    "close_eyes",
    "speak",
    "gesture",
    "leave_room",
    "status",
    "get_my_role",
}
ALLOWED_OPERATIONS_ADMIN = ALLOWED_OPERATIONS_COMMON | {
    "kick_user",
    "random",
}
ALLOWED_OPERATIONS_OWNER = ALLOWED_OPERATIONS_ADMIN | {
    "set_alias",
    "change_right",
    "close_room",
    "set_room_name",
    "deal_cards",
}

RECORDS_DIR = "records"

MANAGER_METHODS = {
    "join_room",
    "leave_room",
    "kick_user",
    "close_room",
    "change_right",
    "set_alias",
    "set_room_name",
    "random",
    "get_room",
    "create_room",
    "deal_cards",
    "get_dashboard",
}
