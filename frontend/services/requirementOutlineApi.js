/** The client reads through Platform and the team works through the Panel. Both get the same shapes. */
const data = async request => (await request).data

export function createPlatformOutlineApi(transport, projectId) {
  const base = `projects/${projectId}/delivery/discovery/`
  return {
    read: () => data(transport.get(base)),
    reveal: async id => (await data(transport.post(`${base}password/`, { id }))).password,
  }
}

export function createPanelOutlineApi(transport, proposalId) {
  const base = `proposals/${proposalId}/requirements-discovery/`
  return {
    read: () => data(transport.get(`${base}outline/`)),
    readAsClient: () => data(transport.get(`${base}outline/?view=client`)),
    write: payload => data(transport.post(`${base}test-data/`, payload)),
    writeCases: payload => data(transport.post(`${base}cases/`, payload)),
    reveal: async id => (await data(transport.post(`${base}test-data/password/`, { id }))).password,
    /** What a document says and what it would change. It saves nothing. */
    validate: markdown => data(transport.post(`${base}validate/`, { markdown })),
    saveDocument: (payload, exists) => data(exists ? transport.patch(base, payload) : transport.post(base, payload)),
    /** Every version of one case, with the notes that only the team reads. */
    versions: code => data(transport.get(`${base}versions/?code=${encodeURIComponent(code)}`)),
    createVersion: payload => data(transport.post(`${base}versions/`, payload)),
  }
}
