import { getTransportService } from '../../../../utils/transport-service.js';
export default defineEventHandler(async event => {
    setHeader(event, 'Cache-Control', 'no-store');
    const service = await getTransportService(useRuntimeConfig(event));
    const id = getRouterParam(event, 'stopId');
    if (!service.hasStop(id)) throw createError({statusCode:404, statusMessage:'Unknown transport stop'});
    const result = await service.refresh(id);
    event.waitUntil(Promise.all([...service.pendingArchives]));
    return result;
});
