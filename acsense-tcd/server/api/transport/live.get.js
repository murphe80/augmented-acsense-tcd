import { getTransportService } from '../../utils/transport-service.js';
export default defineEventHandler(async event => {
    setHeader(event, 'Cache-Control', 'no-store');
    const service = await getTransportService(useRuntimeConfig(event));
    const result = await service.all();
    event.waitUntil(Promise.all([...service.pendingArchives]));
    return result;
});
