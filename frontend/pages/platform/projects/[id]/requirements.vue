<script setup>
/** The discovery is read in «Entregas». The links that were already sent keep opening their case there. */
definePageMeta({ layout: false, middleware: ['platform-auth'] })
const route = useRoute()
const localePath = useLocalePath()
await navigateTo(localePath({ path: `/platform/projects/${route.params.id}/delivery`, query: route.query }), { replace: true, redirectCode: 301 })
</script>
