"""The Allocator as a line-oriented service: the part of the remote protocol that runs on the
ESP32 (MicroPython) or on a PC. Transport-free: feed it one line, get back a reply line or None.

Messages, one JSON object per line:
  {"config": SimulationConfig}  once, no reply
  {"state": ElevatorState}      no reply
  {"request": Request}          reply: the contract Response
Anything else gets {"error": "..."}.
"""
import json


def dumps(obj):
    return json.dumps(obj)


class AllocatorService:
    def __init__(self, allocator):
        self.allocator = allocator

    def handle(self, line):
        try:
            message = json.loads(line)
        except ValueError:
            return dumps({"error": "not JSON"})
        if not isinstance(message, dict) or len(message) != 1:
            return dumps({"error": "expected one of config, state, request"})
        if "config" in message:
            self.allocator.configure(message["config"])
            return None
        if "state" in message:
            self.allocator.on_state(message["state"])
            return None
        if "request" in message:
            response = self.allocator.allocate(message["request"])
            return dumps({"request_id": response["request_id"],
                          "elevator_id": response["elevator_id"]})
        return dumps({"error": "unknown message %s" % list(message)[0]})
