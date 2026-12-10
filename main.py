from agent import CodingAgent


def main():
    agent = CodingAgent(
        model="gpt-6-luna",
        max_steps=10
    )

    task = input("Task: ")

    result = agent.run(task)

    print("\nFinal answer:")
    print(result)


if __name__ == "__main__":
    main()