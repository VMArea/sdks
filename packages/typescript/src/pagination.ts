// Cursor pagination helpers: turn a `{data, nextCursor}` page fetcher into an async iterator.

export interface Page<T> {
  data: T[];
  nextCursor: string | null;
}

export async function* paginate<T>(
  fetchPage: (cursor: string | undefined) => Promise<Page<T>>,
  startCursor?: string,
): AsyncGenerator<T, void, undefined> {
  let cursor = startCursor;
  for (;;) {
    const page = await fetchPage(cursor);
    yield* page.data;
    if (!page.nextCursor) return;
    cursor = page.nextCursor;
  }
}

/** Collect items from a paginated listing, stopping after `limit` items. */
export async function collect<T>(it: AsyncIterable<T>, limit = Infinity): Promise<T[]> {
  const out: T[] = [];
  if (limit <= 0) return out;
  for await (const item of it) {
    out.push(item);
    if (out.length >= limit) break;
  }
  return out;
}
