import { normalizeApiError } from './normalize_api_error';

/**
 * Why a publication on LinkedIn failed, for the notice.
 *
 * When our own server does not answer, or is cut halfway, nobody knows whether
 * the post is out there: the notice cannot say that it was not published.
 */
export function linkedInPublishError(error) {
  return normalizeApiError(error, error.response?.status < 500
    ? 'No se publicó en LinkedIn. Intenta de nuevo.'
    : 'No llegó la respuesta, así que no sabemos si se publicó. Revisa tu perfil antes de volver a intentarlo.').message;
}
