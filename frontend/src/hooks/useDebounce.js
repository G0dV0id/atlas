import { useEffect, useState } from "react";

/**
 * Debounces a fast-changing value by a specified delay (ms).
 * Useful for search input bars to avoid hitting backend API on every keystroke.
 */
export function useDebounce(value, delay = 300) {
  const [debouncedValue, setDebouncedValue] = useState(value);

  useEffect(() => {
    const handler = setTimeout(() => {
      setDebouncedValue(value);
    }, delay);

    return () => {
      clearTimeout(handler);
    };
  }, [value, delay]);

  return debouncedValue;
}
