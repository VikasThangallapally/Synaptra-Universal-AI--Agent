class InMemoryCheckpointer:
    def __init__(self):
        self.states: dict[str, dict] = {}

    def save(self, thread_id: str, state: dict) -> None:
        self.states[thread_id] = state

    def load(self, thread_id: str) -> dict:
        return self.states.get(thread_id, {})
