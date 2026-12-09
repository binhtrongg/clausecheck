/** Raw HTML is deliberately unavailable in answer rendering. */
export default function disabledRaw(): never {
  throw new Error("Raw HTML processing is disabled");
}
