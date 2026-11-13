"""Foreground diagnostic server. Ctrl+C stops only this command's child."""
import signal
import time
from im.runtime import ManagedRuntime


def main():
    runtime = ManagedRuntime()
    def stop(*_):
        raise KeyboardInterrupt
    signal.signal(signal.SIGTERM, stop)
    try:
        runtime.start()
        print("Verified llama.cpp server: http://127.0.0.1:8081; Ctrl+C to stop", flush=True)
        while runtime.process.poll() is None:
            time.sleep(.5)
        raise SystemExit("llama.cpp exited; inspect its log")
    except KeyboardInterrupt:
        pass
    finally:
        runtime.close()


if __name__ == "__main__":
    main()
