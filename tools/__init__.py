from tools.general import forget, look_at_screen, remember, run_command
from tools.history import erase_conversations, recall_conversations
from tools.online import get_weather, look_up, play_youtube
from tools.reminders import cancel_reminder, list_reminders, set_reminder
from tools.system import (close_app, find_files, media_control, open_app, open_file, open_website, pc_status,
                          search_web, set_volume)
from tools.windows import click_in_window, list_windows, read_window, type_in_window

# Every function listed here becomes a tool the brain can use.
ALL_TOOLS = [open_app, close_app, open_website, search_web, look_up, get_weather, play_youtube,
             set_reminder, list_reminders, cancel_reminder, set_volume, media_control, pc_status,
             find_files, open_file, list_windows, read_window, click_in_window, type_in_window,
             look_at_screen, run_command, remember, forget, recall_conversations, erase_conversations]
