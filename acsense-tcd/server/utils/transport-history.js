// Daily totals let the reader expire old samples even when no new uploads arrive.
export function historicalDelay(summary, stopId, departure, now = new Date()) {
    const localDate = new Intl.DateTimeFormat('en-CA', {timeZone:'Europe/Dublin',year:'numeric',month:'2-digit',day:'2-digit'}).format(now);
    const today = localDate.replaceAll('-', '');
    const first = new Date(`${localDate}T12:00:00Z`);
    first.setUTCDate(first.getUTCDate() - 27);
    const cutoff = first.toISOString().slice(0,10).replaceAll('-', '');
    const key = JSON.stringify([stopId, departure.routeId, String(departure.directionId ?? '')]);
    let count = 0, total = 0;
    for (const [date, groups] of Object.entries(summary?.days ?? {})) {
        if (date < cutoff || date > today) continue;
        const value = groups[key];
        if (value?.count > 0 && Number.isFinite(value.totalSeconds) && value.totalSeconds >= 0) {
            count += value.count; total += value.totalSeconds;
        }
    }
    return count ? total / count : null;
}

export function attachHistory(result, summary) {
    if (!result) return result;
    return {...result, departures:result.departures.map(departure => ({...departure,
        historicalDelaySeconds:historicalDelay(summary, result.stopId, departure)}))};
}
