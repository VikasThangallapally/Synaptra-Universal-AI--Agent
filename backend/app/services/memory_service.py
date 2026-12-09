from app.memory.checkpointer import InMemoryCheckpointer
from app.memory.short_term import load_short_term


class MemoryService:
    def __init__(self):
        self.checkpointer = InMemoryCheckpointer()
