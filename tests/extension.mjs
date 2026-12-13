import assert from "node:assert/strict";
import { origin, videoId } from "../extension/links.js";
for (const path of [
  "watch?v=abcdefghij0&t=2",
  "shorts/abcdefghij0",
  "live/abcdefghij0",
  "embed/abcdefghij0",
]) {
  assert.equal(videoId("https://www.youtube.com/" + path), "abcdefghij0");
}
assert.equal(videoId("https://youtu.be/abcdefghij0?si=123"), "abcdefghij0");
for (const value of [
  "https://youtube.com.evil.test/watch?v=abcdefghij0",
  "https://youtube.com/watch?v=abc",
  "https://other.test/watch?v=abcdefghij0",
  null,
])
  assert.equal(videoId(value), undefined);
for (const value of [
  "http://example.test",
  "https://user:pass@example.test",
  "file:///tmp",
  "https://example.test/#token",
  "https://example.test/?token=xyz",
  "https://example.test/path",
])
  assert.throws(() => origin(value, false));
assert.throws(() => origin("https://example.test", true));
assert.equal(origin("http://localhost:3004/", true), "http://localhost:3004");
assert.equal(origin("https://example.test/", false), "https://example.test");

for (const path of ["/app", "/app/"]) {
  assert.equal(
    origin("https://opentube.com.tr" + path, false),
    "https://opentube.com.tr",
  );
  assert.equal(
    origin("http://localhost:3000" + path, true),
    "http://localhost:3000",
  );
}
for (const path of [
  "/app/?token=test",
  "/app/#invite=test",
  "/app/admin",
  "/mcp",
]) {
  assert.throws(() => origin("https://opentube.com.tr" + path, false));
}
