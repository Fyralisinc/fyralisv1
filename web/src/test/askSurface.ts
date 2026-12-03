import { screen, waitFor } from "@testing-library/react";
export const queryAskSurface = () =>
  screen.queryByRole("main", { name: "Ask Fyralis conversation" }) ??
  screen.queryByRole("region", { name: "Ask Fyralis" });
export const getAskSurface = () =>
  queryAskSurface() ?? screen.getByRole("region", { name: "Ask Fyralis" });
export const findAskSurface = () => waitFor(getAskSurface);
export const getAskReturn = (name: string | RegExp) =>
  screen.queryByRole("button", { name: "Close Ask Fyralis" }) ??
  screen.getByRole("button", { name });
