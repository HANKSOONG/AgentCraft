def count_characters(text: str) -> dict:
    counts = {}

    for char in text:
        counts[char] = counts.get(char, 0) + 1

    return counts


def is_palindrome(text: str) -> bool:
    return text == text[::-1]


def longest_unique_substring(text: str) -> int:
    """Return the length of the longest substring without duplicates."""

    last_seen = {}
    left = 0
    longest = 0

    for right, char in enumerate(text):
        if char in last_seen:
            # A previous occurrence only matters if it is inside the window.
            left = max(left, last_seen[char] + 1)

        last_seen[char] = right
        longest = max(longest, right - left + 1)

    return longest


def reverse_words(text: str) -> str:
    return " ".join(text.split()[::-1])