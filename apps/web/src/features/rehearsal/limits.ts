/** Why live practice has stopped. `reopens` is set only for the hourly limit, which clears by itself. */
export type Limit = { reopens?: Date; usedUp?: boolean };

export function limitFrom(seconds: number | null | undefined, usedUp: boolean): Limit {
  return seconds ? { reopens: new Date(Date.now() + seconds * 1000) } : { usedUp };
}

/** Read the limit from a refused request. 503 means live practice is switched off. */
export const readLimit = (response: Response) =>
  limitFrom(Number(response.headers.get("retry-after")), response.status === 429);

export function limitMessage({ reopens, usedUp }: Limit) {
  if (reopens) {
    // Round up, so nobody returns a few seconds early.
    const minute = new Date(Math.ceil(reopens.getTime() / 60000) * 60000);
    return `The hourly live limit has been reached. It opens again at ${minute.toLocaleTimeString([], { hour: "numeric", minute: "2-digit" })}.`;
  }
  return usedUp ? "The live credit limit has been used up. It does not reset by itself." : "Live conversation is turned off right now.";
}
