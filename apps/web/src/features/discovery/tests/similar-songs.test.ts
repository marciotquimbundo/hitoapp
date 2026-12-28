import { afterEach, expect, test, vi } from "vitest";
import { similarSupply } from "../model/similarSongs";
import { similarSongsOn } from "../hooks/useSimilarSongs";

const track = (id: string) => ({
  id,
  title: id,
  artist: "Artist",
  album: null,
  duration_ms: 200_000,
  available: true,
});
const service = (id: string) => ({
  installation_id: "connection",
  installation_revision: 2,
  provider_recording_id: id,
});
const RADIO = "/api/v1/recordings/seed/radio";

function player(total = 1, repeat: "off" | "all" = "off") {
  const listeners = new Set<() => void>();
  const queue = { total, currentIndex: 0 as number | null };
  const view = { repeat };
  return {
    queue,
    view,
    changed: () => listeners.forEach((listener) => listener()),
    port: {
      queueSnapshot: () => ({
        ...queue,
        version: 1,
        currentEntry: null,
        pending: 0,
      }),
      snapshot: () => view as never,
      subscribe: (listener: () => void) => {
        listeners.add(listener);
        return () => listeners.delete(listener);
      },
    },
  };
}

afterEach(() => {
  localStorage.clear();
  vi.useRealTimers();
});

test("library songs arrive at once and later batches wait for the queue to run low", async () => {
  const heard: string[][] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(async (path: string, init: RequestInit) => {
      expect(path).toBe(RADIO);
      heard.push(JSON.parse(init.body as string).heard);
      return Response.json({
        tracks: heard.length === 1 ? ["a", "b", "c", "d"].map(track) : [],
        service_tracks: [],
      });
    }),
  );
  const { port, queue, changed } = player();
  const supply = similarSupply("alice", track("seed"), port, () => true);
  const signal = new AbortController().signal;
  expect(
    (await supply.next(signal)).map((item) => "id" in item && item.id),
  ).toEqual(["a", "b", "c", "d"]);
  queue.total = 5;
  const later = supply.next(signal);
  await Promise.resolve();
  expect(heard).toEqual([["seed"]]);
  queue.currentIndex = 2;
  changed();
  expect(await later).toEqual([]);
  expect(heard[1]).toEqual(["seed", "a", "b", "c", "d"]);
  expect(supply.remaining()).toBe(0);
});

test("service songs are saved one at a time and a failing one is passed over", async () => {
  const saved: string[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(async (path: string, init: RequestInit) => {
      if (path === RADIO)
        return Response.json({
          tracks: [],
          service_tracks: [service("gone"), service("one"), service("two")],
        });
      const id = JSON.parse(init.body as string).provider_recording_id;
      saved.push(id);
      return id === "gone"
        ? Response.json({ error: "Gone" }, { status: 409 })
        : Response.json(track(id));
    }),
  );
  const supply = similarSupply(
    "alice",
    track("seed"),
    player().port,
    () => true,
  );
  const signal = new AbortController().signal;
  expect(await supply.next(signal)).toMatchObject([{ id: "one" }]);
  expect(saved).toEqual(["gone", "one"]);
  expect(await supply.next(signal)).toMatchObject([{ id: "two" }]);
});

test("a busy service is asked again for the same song instead of losing it", async () => {
  vi.useFakeTimers();
  const asked: string[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(async (path: string, init: RequestInit) => {
      if (path === RADIO)
        return Response.json({
          tracks: [],
          service_tracks: [service("one"), service("two")],
        });
      const id = JSON.parse(init.body as string).provider_recording_id;
      asked.push(id);
      return asked.length <= 4
        ? Response.json(
            { error: "Busy", code: "provider_busy" },
            { status: 409 },
          )
        : Response.json(track(id));
    }),
  );
  const supply = similarSupply(
    "alice",
    track("seed"),
    player().port,
    () => true,
  );
  const next = supply.next(new AbortController().signal);
  await vi.advanceTimersByTimeAsync(12_000);
  expect(await next).toMatchObject([{ id: "one" }]);
  expect(asked).toEqual(["one", "one", "one", "one", "one"]);
});

test("turning the setting off ends the queue without another request", async () => {
  const fetch = vi.fn();
  vi.stubGlobal("fetch", fetch);
  const supply = similarSupply(
    "alice",
    track("seed"),
    player().port,
    () => false,
  );
  expect(await supply.next(new AbortController().signal)).toEqual([]);
  expect(supply.remaining()).toBe(0);
  expect(fetch).not.toHaveBeenCalled();
});

test("similar songs are on until this account turns them off", () => {
  expect(similarSongsOn("alice")).toBe(true);
  localStorage.setItem("hito:similar-songs:alice", "off");
  expect(similarSongsOn("alice")).toBe(false);
  expect(similarSongsOn("bob")).toBe(true);
});
