def __init__(self, verbose=False, res=None):
    self.res = res if res is not None else load_resources()
    self.router = Router(embedder=self.res["embedder"])
    self.memory = Memory(window=HISTORY_WINDOW_TURNS)
    self.verbose = verbose