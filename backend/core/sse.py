import queue, threading, json
_subs = []; _lock = threading.Lock()
def subscribe():
    q = queue.Queue()
    with _lock: _subs.append(q)
    return q
def publish(event_type, data):
    payload = json.dumps({"type": event_type, **data})
    with _lock:
        for q in list(_subs):
            try: q.put(payload, block=False)
            except: pass
