import { handleLegacy } from '$lib/server/legacy-hub';

export function GET({ request, url }) {
  return handleLegacy(request, '/lab/veredictos' + url.search);
}
