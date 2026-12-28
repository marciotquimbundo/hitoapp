import type { Schema } from "../../../shared/schema";
import { createElement, type ReactNode } from "react";
import { fireEvent, render } from "@testing-library/react";
import { expect, test, vi } from "vitest";
import ProviderResults from "../components/ProviderResults";
import { resultCovers } from "../api/resultCovers";

vi.mock("@inertiajs/react", () => ({
  Link: ({ href, children, ...rest }: { href: string; children: ReactNode }) =>
    createElement("a", { href, ...rest }, children),
  router: { visit: vi.fn() },
}));

const saved: Schema<"Recording"> = {
  id: "saved",
  library_id: "lib",
  title: "Owned",
  artist: "Library artist",
  inherited_title: "Owned",
  inherited_artist: "Library artist",
  duration_ms: 1000,
  available: true,
  plays_from_services: true,
  liked: false,
};

function installation(
  capabilities: Schema<"Capability">[],
): Schema<"PluginInstallation"> {
  return {
    id: "install/1",
    revision: 4,
    manifest: { capabilities },
  } as Schema<"PluginInstallation">;
}

function covers(capabilities: Schema<"Capability">[]) {
  const { container } = render(
    createElement(ProviderResults, {
      items: [
        { id: "new song", title: "New", artist: "Artist" },
        { id: "owned", title: "Owned", artist: "Artist" },
      ],
      saved: new Map([["owned", saved]]),
      selection: null,
      pending: false,
      canPlay: true,
      service: "Music service",
      cover: resultCovers(installation(capabilities)),
      onSelect: vi.fn(),
    }),
  );
  return [...container.querySelectorAll("img")];
}

test("a result shows the service cover and a saved one keeps its library cover", () => {
  const [result, library] = covers(["search", "artwork"]);
  expect(result.getAttribute("src")).toBe(
    "/api/v1/plugins/install%2F1/recording-artwork?revision=4&recording=new%20song",
  );
  expect(result.getAttribute("loading")).toBe("lazy");
  expect(library.getAttribute("src")).toBe("/api/v1/recordings/saved/artwork");
  const frame = result.parentElement;
  expect(frame?.hasAttribute("data-loaded")).toBe(false);
  fireEvent.load(result);
  expect(frame?.hasAttribute("data-loaded")).toBe(true);
});

test("a service without covers is never asked for one", () => {
  expect(covers(["search"]).map((image) => image.getAttribute("src"))).toEqual([
    "/api/v1/recordings/saved/artwork",
  ]);
});
