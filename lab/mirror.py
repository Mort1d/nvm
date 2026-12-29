"""A local copy of nodejs.org/dist: mirror.py <port> <directory> <bytes per second for archives, 0 for no limit> [address]"""
import functools
import http.server
import os
import sys
import time

RATE = int(sys.argv[3])


class Handler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def copyfile(self, source, outputfile):
        slow = RATE and self.path.endswith((".zip", ".xz", ".gz"))
        try:
            while True:
                chunk = source.read(RATE // 10 if slow else 1 << 20)
                if not chunk:
                    return
                outputfile.write(chunk)
                outputfile.flush()
                if slow:
                    time.sleep(0.1)
        except OSError:
            pass


http.server.ThreadingHTTPServer((sys.argv[4] if len(sys.argv) > 4 else "127.0.0.1", int(sys.argv[1])), functools.partial(Handler, directory=os.path.abspath(sys.argv[2]))).serve_forever()
