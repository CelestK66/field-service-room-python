import json

from .field_service import plan_as_dict, start_from_environment


if __name__ == "__main__":
    print(json.dumps(plan_as_dict(start_from_environment()), indent=2))
