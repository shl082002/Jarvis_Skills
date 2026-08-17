import assert from "node:assert/strict";
import test from "node:test";

import {
  CockpitSocketTransport,
  type SocketLike,
} from "../src/socketTransport.ts";

class FakeSocket implements SocketLike {
  onopen: (() => void) | null = null;
  onmessage: ((event: { data: unknown }) => void) | null = null;
  onclose: (() => void) | null = null;
  onerror: (() => void) | null = null;
  closeCount = 0;

  close(): void {
    this.closeCount += 1;
  }
}

class FakeTimers {
  callbacks = new Map<number, () => void>();
  delays: number[] = [];
  cleared: number[] = [];
  nextId = 1;

  set = (callback: () => void, delay: number): number => {
    const id = this.nextId++;
    this.callbacks.set(id, callback);
    this.delays.push(delay);
    return id;
  };

  clear = (id: number): void => {
    this.cleared.push(id);
    this.callbacks.delete(id);
  };

  fireNext(): void {
    const entry = this.callbacks.entries().next().value as [number, () => void] | undefined;
    assert.ok(entry);
    this.callbacks.delete(entry[0]);
    entry[1]();
  }
}

function fixture() {
  const sockets: FakeSocket[] = [];
  const timers = new FakeTimers();
  let pulls = 0;
  const accepted: unknown[] = [];
  const transport = new CockpitSocketTransport<unknown>({
    url: "ws://127.0.0.1:5678/api/stream",
    makeSocket: () => {
      const socket = new FakeSocket();
      sockets.push(socket);
      return socket;
    },
    pull: () => {
      pulls += 1;
    },
    accept: (state) => accepted.push(state),
    setTimer: timers.set,
    clearTimer: timers.clear,
    random: () => 0,
  }).start();
  return { transport, sockets, timers, accepted, pulls: () => pulls };
}

test("close retries once and error plus close cannot duplicate the timer", () => {
  const f = fixture();
  assert.equal(f.sockets.length, 1);
  f.sockets[0].onerror?.();
  f.sockets[0].onclose?.();
  assert.deepEqual(f.timers.delays, [250]);
  assert.equal(f.timers.callbacks.size, 1);
  f.timers.fireNext();
  assert.equal(f.sockets.length, 2);
});

test("backoff is capped and a successful open resets it and pulls state", () => {
  const f = fixture();
  for (let index = 0; index < 8; index += 1) {
    f.sockets.at(-1)?.onclose?.();
    f.timers.fireNext();
  }
  assert.deepEqual(f.timers.delays, [250, 500, 1000, 2000, 4000, 8000, 8000, 8000]);
  f.sockets.at(-1)?.onopen?.();
  assert.equal(f.pulls(), 1);
  f.sockets.at(-1)?.onclose?.();
  assert.equal(f.timers.delays.at(-1), 250);
});

test("valid frames replace state while malformed frames preserve the last good state", () => {
  const f = fixture();
  f.sockets[0].onmessage?.({ data: '{"watching":1}' });
  f.sockets[0].onmessage?.({ data: "not-json" });
  assert.deepEqual(f.accepted, [{ watching: 1 }]);
});

test("dispose clears ownership and no stale callback resurrects a socket", () => {
  const f = fixture();
  f.sockets[0].onclose?.();
  const staleRetry = [...f.timers.callbacks.values()][0];
  f.transport.dispose();
  assert.equal(f.sockets[0].closeCount, 0);
  assert.equal(f.timers.callbacks.size, 0);
  staleRetry();
  assert.equal(f.sockets.length, 1);
});

test("dispose closes an owned open socket exactly once", () => {
  const f = fixture();
  f.transport.dispose();
  f.transport.dispose();
  assert.equal(f.sockets[0].closeCount, 1);
  assert.equal(f.timers.callbacks.size, 0);
});
