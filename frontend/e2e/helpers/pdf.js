export function pdfFixture(text, ...additionalPages) {
  const pageObject = contentId =>
    `<< /Type /Page /Parent 2 0 R /MediaBox [0 0 200 200] /Resources << /Font << /F1 4 0 R >> >> /Contents ${contentId} 0 R >>`;
  const contentObject = pageText => {
    const stream = `BT /F1 12 Tf 20 100 Td (${pageText}) Tj ET`;
    return `<< /Length ${Buffer.byteLength(stream)} >>\nstream\n${stream}\nendstream`;
  };
  const kids = ['3 0 R', ...additionalPages.map((_, index) => `${6 + index * 2} 0 R`)].join(' ');
  const objects = [
    '<< /Type /Catalog /Pages 2 0 R >>',
    `<< /Type /Pages /Count ${1 + additionalPages.length} /Kids [${kids}] >>`,
    pageObject(5),
    '<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>',
    contentObject(text),
  ];
  for (const pageText of additionalPages) {
    objects.push(pageObject(objects.length + 2), contentObject(pageText));
  }

  let body = '%PDF-1.4\n';
  const offsets = [0];
  objects.forEach((object, index) => {
    offsets.push(Buffer.byteLength(body));
    body += `${index + 1} 0 obj\n${object}\nendobj\n`;
  });
  const xref = Buffer.byteLength(body);
  const entries = offsets.slice(1).map(offset => `${String(offset).padStart(10, '0')} 00000 n `).join('\n');
  body += `xref\n0 ${offsets.length}\n0000000000 65535 f \n${entries}\ntrailer\n<< /Size ${offsets.length} /Root 1 0 R >>\nstartxref\n${xref}\n%%EOF`;
  return Buffer.from(body);
}
