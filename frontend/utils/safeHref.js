/** A link may open a web page, an email or a phone call. Mirrors the backend `safe_href`. */
export const safeHref = (href) => {
  const compact = href.replace(/[\s\u0000-\u001f\u007f]/g, '');
  return !/^[a-z][a-z\d+.-]*:/i.test(compact) || /^(https?:|mailto:|tel:)/i.test(compact);
};
