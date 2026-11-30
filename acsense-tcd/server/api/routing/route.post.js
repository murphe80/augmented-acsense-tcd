import { createWheelchairRouter } from '../../utils/wheelchair-routing.js';
let routerPromise;
export default defineEventHandler(async event => {
    const body = await readBody(event);
    for (const point of [body?.start, body?.end]) {
        if (!Array.isArray(point) || point.length !== 2 || !point.every(Number.isFinite)) {
            throw createError({statusCode:400,statusMessage:'Choose two valid locations on the map.'});
        }
    }
    if (!routerPromise) routerPromise = useStorage('assets:transport').getItem('wheelchair-network.json')
        .then(data => { if (!data?.grid) throw new Error('Routing network unavailable'); return createWheelchairRouter(data); })
        .catch(error => { routerPromise=null; throw error; });
    const router = await routerPromise;
    setHeader(event, 'Cache-Control', 'no-store');
    try { return router.route(body.start,body.end); }
    catch (error) { throw createError({statusCode:422,statusMessage:error.message}); }
});
