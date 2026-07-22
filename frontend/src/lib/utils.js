import { clsx } from "clsx";
import { twMerge } from "tailwind-merge";

/**
 * Merges class names, resolving Tailwind class conflicts sensibly (e.g.
 * cn("px-2", "px-4") -> "px-4", not both applied). This is the standard
 * shadcn/ui utility — every generated component uses it so that
 * consumers can override default styling via a `className` prop without
 * fighting specificity or duplicate utility classes.
 */
export function cn(...inputs) {
  return twMerge(clsx(inputs));
}
