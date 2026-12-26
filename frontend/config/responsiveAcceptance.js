import { PANEL_VIEWPORTS } from './responsive.js';

const module = (label, paths, checklist) => Object.freeze({
  label,
  tag: `@responsive:${label.toLowerCase().replaceAll(' ', '-')}`,
  paths: Object.freeze(paths),
  checklist: Object.freeze(checklist),
});

/**
 * Permanent responsive acceptance matrix.
 *
 * `paths` controls the changed-module gate. `checklist` is the written user
 * journey that must remain useful at every viewport in PANEL_VIEWPORTS.
 */
export const RESPONSIVE_MODULES = Object.freeze({
  foundation: module('foundation', [
    'frontend/assets/styles/',
    'frontend/components/base/',
    'frontend/components/panel/PanelMobileDrawer.vue',
    'frontend/components/panel/PanelSidebar.vue',
    'frontend/composables/usePanelSidebar.js',
    'frontend/config/responsive.js',
    'frontend/layouts/admin.vue',
    'frontend/pages/panel/styleguide.vue',
    'frontend/tailwind.config.js',
  ], [
    'Abrir el menú y llegar a una vista del panel.',
    'Cambiar tabs/filtros y volver al contenido principal.',
    'Abrir y cerrar tabla, modal, acciones y selección de la guía.',
  ]),
  accounting: module('accounting', [
    'frontend/components/accounting/',
    'frontend/pages/panel/accounting/',
  ], [
    'Recorrer los doce tabs sin perder la navegación.',
    'Filtrar, ordenar y abrir una fila representativa.',
    'Abrir los modales largos y completar sus pasos.',
    'Desde Ingresos, seguir por teclado los errores de la cuenta y revisar los interruptores de IVA y vencimiento a 360 px.',
  ]),
  documents: module('documents', [
    'frontend/components/panel/documents/',
    'frontend/pages/panel/documents/index.vue',
    'frontend/pages/panel/documents/statuses.vue',
    'frontend/composables/useFolderPanelWidth.js',
  ], [
    'Abrir y cerrar el selector de carpetas.',
    'Cambiar entre activos y archivados y operar una fila.',
    'Abrir las acciones de carpeta y documento y administrar el catálogo de estados.',
  ]),
  clients: module('clients', [
    'frontend/components/clients/',
    'frontend/components/platform/',
    'frontend/components/requirements/',
    'frontend/layouts/platform.vue',
    'frontend/pages/panel/clients/',
    'frontend/pages/platform/',
  ], [
    'Cambiar estado y filtros sin ocultar el primer cliente.',
    'Leer los datos prioritarios de una tarjeta de cliente.',
    'Abrir acciones y reasignación.',
    'Preparar, publicar y revisar guías de entrega sin perder las conformidades anteriores.',
    'Leer el levantamiento por categorías y copiar el correo y la contraseña de una cuenta de prueba.',
  ]),
  projects: module('projects', [
    'frontend/pages/panel/requirement-packages/',
    'frontend/components/RequirementPackages/',
    'frontend/services/requirementPackagesApi.js',
    'frontend/components/panel/projects/',
    'frontend/pages/panel/projects/',
    'frontend/pages/panel/monitoring/',
    'frontend/pages/panel/procurement/',
    'frontend/components/Procurement/',
    'frontend/stores/procurement.js',
    'frontend/pages/panel/platform/ai.vue',
    'frontend/pages/panel/platform/feature-flags.vue',
  ], [
    'Buscar y cambiar el alcance del listado.',
    'Crear o editar un proyecto.',
    'Revisar cambios de cliente y administrar el catálogo de estados.',
  ]),
  commercial: module('commercial', [
    'frontend/components/AdditionalModules/CatalogOrderModal.vue',
    'frontend/components/AdditionalModules/CatalogSelectionModal.vue',
    'frontend/components/AdditionalModules/CategoryManagerModal.vue',
    'frontend/components/AdditionalModules/ModuleFormModal.vue',
    'frontend/components/AdditionalModules/ShareHistoryModal.vue',
    'frontend/components/BusinessProposal/admin/',
    'frontend/components/BuildingWithUs/admin/',
    'frontend/components/BuildingOnDemand/admin/',
    'frontend/components/WebAppDiagnostic/admin/',
    'frontend/components/proposals/',
    'frontend/components/Financing/',
    'frontend/pages/panel/defaults.vue',
    'frontend/pages/panel/additional-modules/',
    'frontend/pages/panel/requirement-calculator/',
    'frontend/components/RequirementCalculator/',
    'frontend/stores/requirement_calculator.js',
    'frontend/pages/panel/consulting/',
    'frontend/components/Consulting/admin/',
    'frontend/stores/consulting.js',
    'frontend/pages/panel/building-with-us/',
    'frontend/pages/panel/cells/',
    'frontend/pages/panel/partnership-program/',
    'frontend/pages/panel/financing/',
    'frontend/pages/panel/diagnostics/',
    'frontend/pages/panel/hour-packages/',
    'frontend/pages/panel/proposals/',
  ], [
    'Buscar, filtrar y operar propuestas y diagnósticos.',
    'Usar selección múltiple y acciones por fila.',
    'Crear, editar y previsualizar una pieza comercial.',
    'Previsualizar el video de propuestas y controlar su visibilidad global e individual sin desbordar el panel.',
    'Crear o editar un paquete de requerimientos.',
    'Administrar, reordenar, seleccionar y compartir módulos adicionales.',
    'Copiar, abrir, descargar y previsualizar el Programa de Alianza, y mostrar u ocultar su video.',
    'Consultar Programa y Contrato de Building with Us, cambiar el idioma de la vista previa y leer historial y estado del espejo sin desbordar el panel.',
    'Consultar Programa, Economía y Contrato de Células; reproducir y administrar su video, cambiar idioma y visibilidad, y leer historial, tablas y estado del espejo sin desbordar el panel.',
    'Crear, editar y gestionar el ciclo de vida de un otrosí de financiación.',
  ]),
  emails: module('emails', [
    'frontend/components/email/',
    'frontend/components/emails/',
    'frontend/pages/panel/emails/',
    'frontend/pages/panel/proposals/email-deliverability.vue',
    'frontend/pages/panel/proposals/email-templates.vue',
  ], [
    'Completar destinatario, asunto, contenido y adjuntos.',
    'Abrir la vista previa y volver al formulario.',
    'Consultar el historial y sus estados.',
    'Consultar Estado de los emails y reintentar un destinatario fallido desde su detalle.',
  ]),
  communications: module('communications', [
    'frontend/pages/platform/projects/[id]/secure-links.vue',
    'frontend/components/platform/secureLinks/',
    'frontend/components/communications/',
    'frontend/composables/useCommunicationFilters.js',
    'frontend/pages/panel/communications/',
    'frontend/pages/panel/secure-links/',
    'frontend/components/secureLinks/',
    'frontend/composables/useFolderPanelWidth.js',
  ], [
    'Identificar varios hilos compactos sin desplazamiento horizontal.',
    'Crear y gestionar enlaces seguros propios del proyecto, confirmando revocación y reactivación, sin revelar el secreto histórico ni desbordar sus modales.',
    'Cambiar el orden, volver al listado y conservar el criterio activo.',
    'Leer mensajes entrantes y salientes con estado, fecha y adjuntos.',
    'Registrar un mensaje y completar las acciones de auditoría.',
  ]),
  canvas: module('canvas', [
    'frontend/components/panel/documents/DocumentEditor',
    'frontend/components/panel/documents/DocumentPreview',
    'frontend/pages/panel/documents/create.vue',
    'frontend/pages/panel/documents/[id]/edit.vue',
  ], [
    'Editar título, cliente, proyecto y contenido en orden de lectura.',
    'Alternar editor y vista previa.',
    'Guardar o salir mediante el guard de cambios.',
  ]),
  dashboard: module('dashboard', [
    'frontend/components/panel/dashboard/',
    'frontend/components/stats/',
    'frontend/pages/panel/admins/',
    'frontend/pages/panel/data-integrity.vue',

    'frontend/pages/panel/access/',
    'frontend/pages/panel/index.vue',
    'frontend/pages/panel/tasks/',
    'frontend/pages/panel/views.vue',
  ], [
    'Leer pulso, radar y secciones sin cifras truncadas.',
    'Abrir estadísticas y cambiar sus tabs.',
    'Llegar a las acciones rápidas y a las alertas.',
  ]),
  content: module('content', [
    'frontend/components/panel/qr-cards/',
    'frontend/pages/panel/blog/',
    'frontend/pages/panel/linkedin/',
    'frontend/pages/panel/linktrees/',
    'frontend/pages/panel/portfolio/',
    'frontend/pages/panel/qr-cards/',
  ], [
    'Recorrer blog, calendario, LinkedIn, portafolio, QR y linktrees.',
    'Crear o editar una pieza y alcanzar su acción principal.',
    'Abrir preview, menús y confirmaciones sin depender de hover.',
  ]),
  mcp: module('mcp', [
    'frontend/pages/panel/mcps/',
  ], [
    'Expandir un conector y consultar actividad y tools.',
    'Generar un token y cerrar su modal.',
    'Activar o desactivar el conector.',
  ]),
  public: module('public', [
    'frontend/components/AdditionalModules/CatalogView.vue',
    'frontend/components/BuildingWithUs/ProgramView.vue',
    'frontend/components/BuildingWithUs/Onboarding.vue',
    'frontend/components/BuildingWithUs/ProgramSkeleton.vue',
    'frontend/components/BuildingOnDemand/ProgramView.vue',
    'frontend/components/BuildingOnDemand/TierCard.vue',
    'frontend/components/BuildingOnDemand/TermSelector.vue',
    'frontend/components/BuildingOnDemand/BagEstimator.vue',
    'frontend/components/BuildingOnDemand/Onboarding.vue',
    'frontend/components/BuildingOnDemand/ProgramSkeleton.vue',
    'frontend/components/ExplainerVideoCard.vue',
    'frontend/components/Financing/',
    'frontend/components/PublicGuidedTour.vue',
    'frontend/components/PublicDocumentAction.vue',
    'frontend/components/PublicDocumentShareButton.vue',
    'frontend/composables/usePublicDocumentTheme.js',
    'frontend/composables/useBuildingWithUsTheme.js',
    'frontend/utils/buildingWithUs.js',
    'frontend/composables/useBuildingOnDemandTheme.js',
    'frontend/utils/buildingOnDemand.js',
    'frontend/composables/useExplainerVideos.js',
    'frontend/components/BusinessProposal/',
    'frontend/components/Linktree/',
    'frontend/components/WebAppDiagnostic/public/',
    'frontend/components/home/',
    'frontend/components/landing/',
    'frontend/components/layouts/FooterDesktop.vue',
    'frontend/components/layouts/FooterMobile.vue',
    'frontend/components/pages/',
    'frontend/layouts/default.vue',
    'frontend/pages/about-us.vue',
    'frontend/pages/additional-modules/',
    'frontend/pages/consulting/',
    'frontend/components/Consulting/',
    'frontend/composables/useConsultingTheme.js',
    'frontend/utils/consulting.js',
    'frontend/pages/building-with-us/',
    'frontend/pages/building-on-demand/',
    'frontend/pages/blog/',
    'frontend/pages/contact',
    'frontend/pages/diagnostic/',
    'frontend/pages/partnership-program/',
    'frontend/pages/index.vue',
    'frontend/pages/landing-',
    'frontend/pages/lk/',
    'frontend/pages/portfolio-works/',
    'frontend/pages/privacy-policy.vue',
    'frontend/pages/proposal/',
    'frontend/pages/terms-and-conditions.vue',
    'frontend/pages/waiter/',
    'frontend/components/legal/',
  ], [
    'Abrir home, landings, contacto, blog, portafolio, legales y las páginas de Waiter.',
    'Abrir un linktree y usar sus acciones principales.',
    'Recorrer una propuesta y un diagnóstico compartidos.',
    'Explorar el catálogo de módulos, abrir detalles y descargar la selección.',
    'Comparar las dos opciones de alianza, expandir condiciones y descargar el booklet.',
    'Recorrer los modelos de Building with Us, expandir una FAQ y usar idioma, guía, tema, compartir y PDF sin cubrir el contenido.',
    'Comparar los niveles de Building on Demand, cambiar el plazo, estimar tareas por roles, expandir una FAQ y usar idioma, guía, tema, compartir y PDF sin cubrir el contenido.',
    'Reproducir el video explicativo y recorrer el tour guiado sin desbordar el hero.',
    'Reproducir el video de bienvenida de propuestas sobre sus cuatro opciones y detenerlo al elegir una.',
    'Confirmar que controles flotantes no cubren el contenido.',
  ]),
});

export const RESPONSIVE_MODULE_NAMES = Object.freeze(Object.keys(RESPONSIVE_MODULES));
export const RESPONSIVE_VIEWPORT_NAMES = Object.freeze(Object.keys(PANEL_VIEWPORTS));

const ALL_MODULES_PATHS = Object.freeze([
  '.testquality.yml',
  '.github/workflows/responsive-acceptance.yml',
  'docs/RESPONSIVE_QA_TEST_SCRIPT.md',
  // Every page is built from these four.
  'frontend/app.vue',
  'frontend/config/responsive.js',
  'frontend/nuxt.config.ts',
  'frontend/package-lock.json',
  'frontend/config/responsiveAcceptance.js',
  'frontend/e2e/helpers/test.js',
  'frontend/package.json',
  'frontend/playwright.config.js',
  'frontend/scripts/check-responsive-contract.mjs',
  'frontend/scripts/run-responsive-changed.mjs',
]);

// From e2e/, only what decides a responsive result: its specs, the shared
// helpers, the reporters and the global setup. The other specs run in their own
// suite, and a flow definition only feeds the coverage report.
const ALL_MODULES_PREFIXES = Object.freeze([
  'frontend/assets/styles/',
  'frontend/components/base/',
  'frontend/e2e/global-setup.js',
  'frontend/e2e/helpers/',
  'frontend/e2e/reporters/',
  'frontend/e2e/responsive/',
  'frontend/layouts/admin.vue',
  'frontend/tailwind.config.js',
]);

const UI_PREFIXES = Object.freeze([
  'frontend/components/',
  'frontend/layouts/',
  'frontend/pages/',
]);

export function modulesForChangedFiles(files) {
  const normalized = files.map((file) => file.replaceAll('\\', '/'));
  if (normalized.some((file) => (
    ALL_MODULES_PATHS.includes(file)
    || ALL_MODULES_PREFIXES.some((path) => file.startsWith(path))
  ))) {
    return [...RESPONSIVE_MODULE_NAMES];
  }

  const matched = RESPONSIVE_MODULE_NAMES.filter((name) => {
    const paths = RESPONSIVE_MODULES[name].paths;
    return normalized.some((file) => paths.some((path) => file.startsWith(path)));
  });

  // A new UI surface must never silently bypass responsive acceptance just
  // because its directory has not been added to the registry yet. The
  // contract job will force ownership for pages; this conservative fallback
  // protects new shared components and layouts too.
  if (matched.length === 0 && normalized.some((file) => UI_PREFIXES.some((path) => file.startsWith(path)))) {
    return [...RESPONSIVE_MODULE_NAMES];
  }

  return matched;
}

/** Every catalog view has one accountable responsive module or dependency. */
export function responsiveOwnerForView(sectionId, view) {
  if (view.url.startsWith('/panel/requirement-packages')) return 'projects';
  if (view.url.startsWith('/panel/procurement')) return 'projects';
  if (view.url === '/panel/platform/ai' || view.url === '/panel/platform/feature-flags') return 'projects';
  if (view.url === '/platform/projects/:id/secure-links') return 'communications';
  const { file, url } = view;
  if (sectionId.startsWith('public-') || view.audience === 'public') return 'public';
  if (sectionId === 'panel-accounting') return 'accounting';
  if (sectionId === 'panel-data-integrity') return 'dashboard';
  if (sectionId === 'panel-mcps') return 'mcp';
  if (sectionId === 'client-platform') return 'clients';

  if (url === '/panel/login' || url === '/panel/styleguide') return 'foundation';
  if (url === '/panel/clients') return 'clients';
  if (url === '/panel/projects' || url === '/panel/projects/statuses' || url === '/panel/projects/hosting' || url === '/panel/projects/:id/ideas' || url === '/panel/monitoring' || url === '/panel/platform/help') return 'projects';
  if (url === '/panel/documents' || url === '/panel/documents/statuses') return 'documents';
  if (url === '/panel/communications' || url === '/panel/secure-links') return 'communications';
  if (file === 'frontend/pages/panel/documents/create.vue' || file === 'frontend/pages/panel/documents/[id]/edit.vue') return 'canvas';
  if (url === '/panel/emails' || url.includes('/email-')) return 'emails';
  if (url.startsWith('/panel/proposals') || url.startsWith('/panel/diagnostics') || url.startsWith('/panel/requirement-calculator') || url.startsWith('/panel/consulting') || url.startsWith('/panel/hour-packages') || url.startsWith('/panel/additional-modules') || url.startsWith('/panel/partnership-program') || url.startsWith('/panel/financing') || url.startsWith('/panel/building-with-us') || url === '/panel/cells' || url === '/panel/defaults') return 'commercial';
  if (url.startsWith('/panel/blog') || url.startsWith('/panel/linkedin') || url.startsWith('/panel/portfolio') || url.startsWith('/panel/qr-cards') || url.startsWith('/panel/linktrees')) return 'content';
  if (url === '/panel' || url.startsWith('/panel/tasks') || url.startsWith('/panel/admins') || url.startsWith('/panel/access') || url === '/panel/views') return 'dashboard';
  return null;
}
