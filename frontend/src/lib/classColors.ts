export const CLASS_COLORS: Record<string, string> = {
  person: '#5e6ad2',
  bicycle: '#f59e0b',
  car: '#22c55e',
  motorcycle: '#ec4899',
  bus: '#0ea5e9',
  truck: '#eab308',
}

export function getClassColor(className: string): string {
  return CLASS_COLORS[className] ?? '#6b7280'
}

/** Text color that reads well on top of a class color. */
export function getLabelTextColor(className: string): string {
  // Every class color is light enough for dark text, except person and the fallback.
  return className in CLASS_COLORS && className !== 'person' ? '#0a0a0a' : '#ffffff'
}
