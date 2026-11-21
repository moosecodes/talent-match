import { savedCode } from "./api";

// Invite links look like https://talent.moosecodes.net/?code=amber-cove-123.
// The code is remembered as the login, and AuthProvider checks it with the
// server on load: that records the visit (even if the visitor only browses
// the free demo) and unlocks the live features. Invalid codes are forgotten.
export function acceptInviteCode(): void {
  const url = new URL(window.location.href);
  const code = url.searchParams.get("code")?.trim();
  if (!code) return;
  url.searchParams.delete("code");
  window.history.replaceState(null, "", url.pathname + url.search + url.hash); // keep it out of the address bar
  savedCode.set(code);
}
