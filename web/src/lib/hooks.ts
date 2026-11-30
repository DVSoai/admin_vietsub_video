import { useCallback, useEffect, useRef, useState } from "react";

/** Tải dữ liệu; `every` > 0 thì tự làm mới (bỏ qua khi tab trình duyệt đang ẩn). */
export function usePoll<T>(load: () => Promise<T>, deps: unknown[], every = 0) {
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState("");
  const alive = useRef(true);
  // eslint-disable-next-line react-hooks/exhaustive-deps
  const fn = useCallback(load, deps);
  const reload = useCallback(async () => {
    try {
      const d = await fn();
      if (alive.current) {
        setData(d);
        setError("");
      }
    } catch (e) {
      if (alive.current) setError((e as Error).message);
    }
  }, [fn]);
  useEffect(() => {
    alive.current = true;
    void reload();
    if (!every) {
      return () => {
        alive.current = false;
      };
    }
    const t = window.setInterval(() => {
      if (!document.hidden) void reload();
    }, every);
    return () => {
      alive.current = false;
      window.clearInterval(t);
    };
  }, [reload, every]);
  return { data, error, reload, setData };
}
