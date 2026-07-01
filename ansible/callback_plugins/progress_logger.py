"""
ansible/callback_plugins/progress_logger.py

Streams a JSON line per host-task-completion event to the file path
given in the PROGRESS_LOG_FILE environment variable, so the Python
orchestrator can render a live progress bar for each batch while
ansible-playbook is still running. This is a notification-type
callback and runs alongside the normal stdout callback (set to
`json` in ansible.cfg), it does not replace it.
"""

import json
import os
import time

from ansible.plugins.callback import CallbackBase

DOCUMENTATION = """
    name: progress_logger
    type: notification
    short_description: Streams per-host task progress for live terminal display
    description:
      - Writes one JSON line per completed host task to the file named
        by the PROGRESS_LOG_FILE environment variable.
"""


class CallbackModule(CallbackBase):
    CALLBACK_VERSION = 2.0
    CALLBACK_TYPE = "notification"
    CALLBACK_NAME = "progress_logger"

    def __init__(self):
        super(CallbackModule, self).__init__()
        self.progress_file = os.environ.get("PROGRESS_LOG_FILE")

    def _write(self, host, task, status):
        if not self.progress_file:
            return
        try:
            with open(self.progress_file, "a") as f:
                f.write(
                    json.dumps(
                        {"host": host, "task": task, "status": status, "time": time.time()}
                    )
                    + "\n"
                )
        except OSError:
            pass

    def v2_runner_on_ok(self, result):
        self._write(result._host.get_name(), result.task_name or result._task.action, "ok")

    def v2_runner_on_failed(self, result, ignore_errors=False):
        self._write(result._host.get_name(), result.task_name or result._task.action, "failed")

    def v2_runner_on_unreachable(self, result):
        self._write(result._host.get_name(), result.task_name or result._task.action, "unreachable")
