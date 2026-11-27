from realink.engine.bus import EngineError


class FakeBus:
    def __init__(self):
        self.props, self.returns, self.calls, self.subs = {}, {}, [], []

    def call(self, path, iface, method, signature="()", args=(), timeout_ms=5000):
        self.calls.append((path, method, args))
        result = self.returns.get((path, method))
        if isinstance(result, Exception):
            raise result
        return result

    def get(self, path, iface, prop):
        try:
            return self.props[(path, iface, prop)]
        except KeyError:
            raise EngineError(f"no property {prop}")

    def subscribe(self, path, iface, signal, callback):
        self.subs.append((path, iface, signal, callback))

    def emit(self, path, iface, signal, *args):
        for p, i, s, callback in self.subs:
            if p in (None, path) and (i, s) == (iface, signal):
                callback(path, args)
