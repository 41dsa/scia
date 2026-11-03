import { useEffect, useState } from "react";
import { errorMessage } from "../api/client";
import { useRefresh } from "../context/RefreshContext";

export function useQuery<T>(loader: () => Promise<T>, deps: ReadonlyArray<unknown>) {
  const { tick } = useRefresh();
  const [localTick, setLocalTick] = useState(0);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [data, setData] = useState<T | null>(null);

  useEffect(() => {
    let alive = true;
    setLoading(true);
    setError("");
    loader()
      .then((result) => {
        if (alive) setData(result);
      })
      .catch((reason) => {
        if (alive) {
          setData(null);
          setError(errorMessage(reason));
        }
      })
      .finally(() => {
        if (alive) setLoading(false);
      });
    return () => {
      alive = false;
    };
    // deps identify the request; loader closes over the latest query when they change.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [tick, localTick, ...deps]);

  return { loading, error, data, reload: () => setLocalTick((value) => value + 1) };
}
