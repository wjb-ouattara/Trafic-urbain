"""Commands that change the simulated city, whoever sends them: web page, Unity, React, scenario or replay."""
import math


def finite_number(value):
    if isinstance(value, bool):
        raise ValueError(f"number expected, got {value!r}")
    number = float(value)
    if not math.isfinite(number):
        raise ValueError(f"finite number expected, got {value!r}")
    return number


def boolean(value):
    if not isinstance(value, bool):
        raise ValueError(f"true or false expected, got {value!r}")
    return value


# action -> field -> (converter, default value or REQUIRED)
REQUIRED = object()
FIELDS = {
    "create_accident": {"lon": (finite_number, REQUIRED), "lat": (finite_number, REQUIRED),
                        "duration": (lambda v: min(3600.0, max(60.0, finite_number(v))), 600.0),
                        "all_lanes": (boolean, False)},
    "clear_accidents": {},
    "set_sensor_failure": {"road": (str, REQUIRED), "failed": (boolean, REQUIRED)},
    "set_demand": {"factor": (lambda v: min(3.0, max(0.0, finite_number(v))), REQUIRED)},
}


def parse_command(command):
    """Check a command and fill in its default values. Raises ValueError with a readable message."""
    action = command.get("action")
    if action not in FIELDS:
        raise ValueError(f"unknown action {action!r}, expected one of: {', '.join(FIELDS)}")
    fields = FIELDS[action]
    unknown = set(command) - set(fields) - {"action"}
    if unknown:
        raise ValueError(f"{action}: unknown field {sorted(unknown)[0]!r}")
    parsed = {"action": action}
    for name, (convert, default) in fields.items():
        if name not in command and default is REQUIRED:
            raise ValueError(f"{action}: missing field {name!r}")
        try:
            parsed[name] = convert(command[name]) if name in command else default
        except (TypeError, ValueError) as error:
            raise ValueError(f"{action}: {name}: {error}") from None
    return parsed


def apply_command(engine, command, origin):
    """Log a parsed command with its simulated time and origin, then apply it."""
    engine.log_event("command", origin=origin, **command)
    parameters = {k: v for k, v in command.items() if k != "action"}
    return getattr(engine, command["action"])(**parameters)
