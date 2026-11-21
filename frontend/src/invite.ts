import { api, savedCode } from "./api";

// Invite links look like https://talent.moosecodes.net/?code=amber-cove-123.
// Checking the code once records the visit (even if the visitor only browses
// the free demo) and remembers it for the tab, so live features just work.
export function acceptInviteCode(): void {
  const url = new URL(window.location.href);
  const code = url.searchParams.get("code")?.trim();
  if (!code) return;
  url.searchParams.delete("code");
  window.history.replaceState(null, "", url.pathname + url.search + url.hash); // keep it out of the address bar
  savedCode.set(code); // right away, so a link straight to a gated page unlocks it
  api.checkCode(code).catch(() => savedCode.clear()); // invalid or disabled: demo only
}
