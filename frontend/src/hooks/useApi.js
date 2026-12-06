import { useEffect, useRef, useState } from 'react'

/**
 * Loads data with a service call and shows loading / error states:
 *
 *   const trips = useApi(() => tripsService.list(params), params.toString())
 *
 * loader — a function that calls a service and returns a Promise;
 * key    — a string: when it changes (e.g. the query string), the data is loaded again;
 *          key = null → nothing is loaded.
 * Returns { data, error, loading, reload }.
 */
export function useApi(loader, key) {
  // always call the newest loader, without making it an effect dependency
  const loaderRef = useRef(loader)
  useEffect(() => {
    loaderRef.current = loader
  })

  const [result, setResult] = useState({ key: null, data: null, error: null })
  const [version, setVersion] = useState(0)

  useEffect(() => {
    if (key == null) return    // nothing to load
    let ignore = false         // an old, slow answer must not overwrite a newer one
    loaderRef.current()
      .then((data) => { if (!ignore) setResult({ key, data, error: null }) })
      .catch((error) => { if (!ignore) setResult({ key, data: null, error }) })
    return () => { ignore = true }
  }, [key, version])

  const reload = () => setVersion((v) => v + 1)   // load again after a change (delete, save...)
  if (key == null) return { data: null, error: null, loading: false, reload }

  const isCurrent = result.key === key   // the result belongs to what we show now
  return {
    data: isCurrent ? result.data : null,
    error: isCurrent ? result.error : null,
    loading: !isCurrent,
    reload,
  }
}