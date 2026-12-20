import argparse
import json

from agent import CodingAgent


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--auto", action="store_true", help="Run sandbox commands without confirmation.")
    parser.add_argument("--name", default="manual", help="Name prefix for the run directory.")
    parser.add_argument("task", nargs="?", help="Task to execute.")
    args = parser.parse_args()

    agent = CodingAgent(
        model="gpt-6-luna",
        max_steps=10,
        interactive=not args.auto
    )

    task = args.task if args.task is not None else input("Task: ")

    result = agent.run(task, task_name=args.name)

    print("\nFinal answer:")
    print(result)
    print("\nTask metrics:")
    print(json.dumps(agent.metrics, indent=2))


if __name__ == "__main__":
    main()
