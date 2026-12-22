/** Cutting a file into the parts S3 takes, and sending them a few at a time. */

/** [start, end) of each part of a file. */
export function partsOf(size: number, partSize: number): {start: number; end: number}[] {
  const out: {start: number; end: number}[] = [];
  for (let start = 0; start < size; start += partSize) out.push({start, end: Math.min(start + partSize, size)});
  return out;
}

/** Run `fn(0..count-1)`, at most `limit` at a time. The first failure stops new ones starting and is thrown once those running end. */
export async function pool(count: number, limit: number, fn: (i: number) => Promise<void>): Promise<void> {
  let next = 0;
  let failed: unknown = null;
  let didFail = false;
  const run = async () => {
    while (!didFail && next < count) {
      const i = next++;
      try { await fn(i); } catch (e) { failed = e; didFail = true; return; }
    }
  };
  await Promise.all(Array.from({length: Math.min(limit, count)}, run));
  if (didFail) throw failed;
}
