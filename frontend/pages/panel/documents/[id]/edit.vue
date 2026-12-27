<template>
  <div class="w-full">
    <DashboardRadarDestination kind="documents_overdue" :id="Number(route.params.id)" :ready="Boolean(openDocument && !loadError)" target="[data-testid=doc-editor-header]" />
    <header
      class="mb-6 grid grid-cols-1 gap-4 panel-landscape:grid-cols-[minmax(0,1fr)_auto] panel-landscape:items-end"
      data-testid="doc-editor-header"
    >
      <div class="min-w-0">
        <NuxtLink
          :to="returnTarget"
          class="inline-flex items-center gap-1 text-sm text-text-muted hover:text-text-default transition-colors"
          :aria-label="returnLabel"
        >
          <BaseActionIcon action="back" />
          {{ returnLabel }}
        </NuxtLink>
        <p v-if="openDocument" class="mt-2 text-xs tabular-nums text-text-muted" data-testid="document-detail-id">#{{ openDocument.id }}</p>
        <h1
          class="mt-2 line-clamp-2 break-words text-2xl font-light leading-tight text-text-default"
          :title="openDocument?.title || 'Editar Documento'"
          data-testid="doc-editor-title"
        >
          {{ openDocument?.title || 'Editar Documento' }}
        </h1>
        <nav
          v-if="openDocument"
          class="mt-1.5 flex min-w-0 flex-wrap items-center gap-x-1 text-xs text-text-subtle"
          aria-label="Ubicación del documento"
          :title="documentLocationPath"
          data-testid="doc-location-path"
        >
          <BaseActionIcon action="folders" class="mr-0.5 flex-shrink-0" />
          <template v-for="(segment, index) in documentLocationSegments" :key="`${index}-${segment.label}`">
            <span
              v-if="index"
              class="select-none text-text-subtle"
              aria-hidden="true"
            >/</span>
            <NuxtLink
              :to="segment.to"
              class="cursor-pointer break-words rounded px-1 py-0.5 transition-colors hover:bg-surface-muted hover:text-text-default focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
              :data-testid="`doc-location-segment-${index}`"
            >
              {{ segment.label }}
            </NuxtLink>
          </template>
        </nav>
        <p
          v-if="openDocument"
          class="mt-1 flex min-w-0 items-center gap-1 text-sm text-text-muted"
          data-testid="doc-editor-metadata"
        >
          <span class="flex-shrink-0">
            {{ form.is_client_visible ? 'Visible en el portal' : 'No visible en el portal' }}
          </span>
          <span aria-hidden="true">·</span>
          <span class="min-w-0 truncate" :title="headerClientLabel || 'Sin cliente'">
            {{ headerClientLabel || 'Sin cliente' }}
          </span>
        </p>
        <BaseBadge
          v-if="openDocument?.display_state"
          class="mt-2"
          :variant="openDocument.display_state.variant"
          size="sm"
          data-testid="doc-derived-state"
        >
          {{ openDocument.display_state.label }}
        </BaseBadge>
        <DocumentStateList
          v-else-if="openDocument && !isCollectionAccount"
          class="mt-2"
          :episodes="workflowEpisodes"
          :max-visible="4"
          show-history
          @history="showStateHistory = true"
        />
      </div>
      <div
        v-if="openDocument && !loadError"
        class="flex min-w-0 flex-col gap-2 panel-portrait:flex-row panel-portrait:items-center panel-landscape:flex-shrink-0 panel-landscape:justify-end"
        data-testid="doc-header-actions"
      >
        <BaseButton
          variant="secondary"
          size="md"
          class="w-full whitespace-nowrap panel-portrait:w-auto"
          data-testid="doc-thread-action"
          @click="showThreadModal = true"
        >
          <BaseActionIcon action="link" />
          {{ documentStore.currentDocument?.thread_summary
            ? `Hilo · ${documentStore.currentDocument.thread_summary.document_count}`
            : 'Enlazar documentos' }}
        </BaseButton>
        <div ref="documentActionsRef" class="flex justify-end whitespace-nowrap" data-testid="doc-document-actions">
          <BaseActionMenu
            v-if="!documentStore.currentDocument?.proposal_source"
            :items="downloadItems"
            :label="isDownloading ? 'Descargando…' : 'Acciones'"
            :disabled="isDownloading"
            variant="ghost"
            testid="doc-document-actions-trigger"
          />
        </div>
        <div
          class="grid grid-cols-2 gap-2 border-t border-border-muted pt-2 panel-portrait:flex panel-portrait:items-center panel-portrait:border-l panel-portrait:border-t-0 panel-portrait:pl-3 panel-portrait:pt-0"
          role="group"
          :aria-label="contractMirror && !editableModuleContract ? 'Consulta del documento' : 'Acciones de edición'"
          data-testid="doc-edit-actions"
        >
          <BaseButton
            as="NuxtLink"
            :to="returnTarget"
            variant="secondary"
            size="md"
            class="w-full whitespace-nowrap panel-portrait:w-auto"
            data-testid="doc-cancel"
          >
            {{ contractMirror && !editableModuleContract ? 'Volver' : 'Cancelar' }}
          </BaseButton>
          <BaseButton
            v-if="(!contractMirror || editableModuleContract) && !documentStore.currentDocument?.proposal_source"
            variant="primary"
            size="md"
            type="submit"
            form="doc-edit-form"
            class="w-full whitespace-nowrap panel-portrait:w-auto"
            data-testid="doc-save"
            :loading="documentStore.isUpdating"
            :disabled="Boolean(saveBlockReasons.length)"
            :disabled-reason="saveBlockReasons.join(' ')"
          >
            {{ documentStore.isUpdating ? 'Guardando...' : (hasChanges ? 'Guardar cambios' : 'Guardar') }}
          </BaseButton>
        </div>
      </div>
    </header>

    <!-- Llegar por URL directa a un archivado no daría ninguna señal de que
         está fuera de circulación: la lista ya no lo muestra. -->
    <BaseAlert
      v-if="openDocument?.is_archived && !loadError"
      variant="warning"
      title="Este documento está archivado"
      class="mb-6"
      data-testid="document-archived-banner"
    >
      <p>No aparece en el listado, en la búsqueda ni en los contadores.</p>
      <div class="mt-3">
        <BaseButton
          variant="secondary"
          size="sm"
          :loading="documentStore.isUpdating"
          @click="handleUnarchive"
        >
          Restaurar
        </BaseButton>
      </div>
    </BaseAlert>

    <BaseAlert
      v-if="documentEmailUsage.count > 0 && !loadError"
      variant="info"
      class="mb-6"
      data-testid="document-email-usage"
    >
      <div>
        <p class="font-medium">
          Este documento se envió en {{ documentEmailUsage.count }}
          correo{{ documentEmailUsage.count === 1 ? '' : 's' }}.
        </p>
        <div class="mt-3 grid gap-2 sm:grid-cols-2">
          <NuxtLink
            v-for="usage in documentEmailUsage.results"
            :key="usage.email_log_id"
            :to="localePath({
              path: '/panel/emails',
              query: { tab: 'history', email: usage.email_log_id },
            })"
            class="rounded-lg border border-border-muted bg-surface/70 px-3 py-2 text-sm hover:border-border-default"
            :data-testid="`document-email-${usage.email_log_id}`"
          >
            <span class="block break-words font-semibold text-text-default">{{ usage.subject }}</span>
            <span class="mt-0.5 block break-all text-xs text-text-subtle">
              {{ usage.recipient }} · {{ formatDate(usage.sent_at) }}
            </span>
            <span class="mt-1 block break-words text-xs text-text-muted">
              {{ usage.attachments.map(item => item.filename).join(', ') }}
            </span>
          </NuxtLink>
        </div>
      </div>
    </BaseAlert>

    <BaseAlert
      v-if="documentCommunications.count > 0 && !loadError"
      variant="info"
      class="mb-6"
      data-testid="document-communications-usage"
    >
      <div>
        <p class="font-medium">
          Este documento se usó en {{ documentCommunications.count }}
          comunicación{{ documentCommunications.count === 1 ? '' : 'es' }} con clientes.
        </p>
        <div class="mt-3 grid gap-2 sm:grid-cols-2">
          <NuxtLink
            v-for="usage in documentCommunications.results"
            :key="usage.message.id"
            :to="{
              path: '/panel/communications',
              query: { thread: usage.thread.id },
            }"
            class="rounded-lg border border-border-muted bg-surface/70 px-3 py-2 text-sm hover:border-border-default"
            :data-testid="`document-communication-${usage.message.id}`"
          >
            <span class="block font-semibold text-text-default">{{ usage.thread.title }}</span>
            <span class="mt-0.5 block text-xs text-text-subtle">
              {{ usage.message.direction_display }} · {{ usage.message.channel_display }} ·
              {{ usage.message.subject || usage.message.content.slice(0, 80) }}
            </span>
          </NuxtLink>
        </div>
      </div>
    </BaseAlert>

    <div
      v-if="documentStore.isLoading || !(openDocument || loadError)"
      class="grid grid-cols-1 gap-6 panel-landscape:grid-cols-[20rem_minmax(0,1fr)] panel-desktop:grid-cols-[24rem_minmax(0,1fr)]"
      role="status"
    >
      <span class="sr-only">Cargando documento...</span>
      <div class="bg-surface rounded-xl shadow-sm border border-border-muted p-6 space-y-4" aria-hidden="true">
        <BaseSkeleton class="w-1/3" />
        <BaseSkeleton variant="card" class="!h-10" />
        <BaseSkeleton variant="card" class="!h-10" />
        <BaseSkeleton variant="card" class="!h-10" />
      </div>
      <div class="bg-surface rounded-xl shadow-sm border border-border-muted p-6" aria-hidden="true">
        <BaseSkeleton variant="card" class="!h-96" />
      </div>
    </div>

    <BaseAlert v-else-if="loadError" variant="danger" title="No se pudo cargar el documento">
      <p>Verifica tu conexión e inténtalo de nuevo.</p>
      <div class="mt-3 flex items-center gap-4">
        <BaseButton variant="secondary" size="sm" @click="reloadDocument">Reintentar</BaseButton>
        <BaseButton as="NuxtLink" :to="returnTarget" variant="link" size="sm">
          <BaseActionIcon action="back" />
          {{ returnLabel }}
        </BaseButton>
      </div>
    </BaseAlert>

    <section v-else-if="documentStore.currentDocument?.proposal_source" class="space-y-4" data-testid="document-shared-source">
      <p class="text-sm text-text-muted">{{ $i18n.locale.startsWith('en') ? 'This resource is shared with the proposal. Edit its source to prepare a draft; approved revisions remain unchanged.' : 'Este recurso se comparte con la propuesta. Editar su fuente prepara un borrador y conserva las revisiones aprobadas.' }}</p>
      <BaseButton as="NuxtLink" :to="localePath(documentStore.currentDocument.proposal_source.source_editor_url)" variant="secondary" data-testid="document-edit-source">{{ $i18n.locale.startsWith('en') ? 'Edit shared source' : 'Editar fuente compartida' }}</BaseButton>
      <ProposalSharedBinary :source="documentStore.currentDocument.proposal_source" @updated="handleSharedSourceUpdated" />
      <ProposalSharedDocuments :proposal-id="documentStore.currentDocument.proposal_source.proposal_id" :refresh-key="documentStore.currentDocument.proposal_source.source_hash" />
    </section>
    <EntityHistoryTabs v-else-if="documentStore.currentDocument" entity-type="document" :object-id="route.params.id">
    <form
      id="doc-edit-form"
      class="grid grid-cols-1 gap-6 panel-landscape:grid-cols-[20rem_minmax(0,1fr)] panel-desktop:grid-cols-[24rem_minmax(0,1fr)]"
      @submit.prevent="handleSave"
    >
      <!-- Requisito 6: un documento emitido no se reasigna ni se reescribe.
           El form queda visible (consultarlo sigue valiendo) con el guardado
           apagado; el backend rechaza igual con collection_account_locked. -->
      <BaseAlert
        v-if="lockedCuenta && !generatedSnapshot"
        variant="warning"
        class="panel-landscape:col-span-2"
        data-testid="doc-locked-cuenta-alert"
      >
        Cuenta de cobro emitida: este documento es de sólo lectura aquí.
        Si hubo un error, anúlala y emite una nueva desde
        Contabilidad → Cuentas de cobro.
      </BaseAlert>

      <BaseAlert
        v-if="contractMirror"
        variant="info"
        class="panel-landscape:col-span-2"
        data-testid="doc-contract-mirror-alert"
      >
        <template v-if="editableModuleContract">
          <p>{{ t(moduleContractKey('editorHint')) }}</p>
          <BaseButton as="NuxtLink" :to="localePath(moduleContractPath)" variant="link" class="mt-2" data-testid="doc-module-contract-link">
            <BaseActionIcon action="back" />
            <span>{{ t(moduleContractKey('backToModule')) }}</span>
          </BaseButton>
        </template>
        <template v-else>
        Contrato vigente, en solo lectura. Este documento muestra en vivo el
        contenido de la plantilla predeterminada de esta variante.
        Se consulta y se descarga en PDF o Markdown; conserva su ubicación en Contratos.
        </template>
      </BaseAlert>

      <BaseAlert
        v-if="generatedSnapshot"
        variant="info"
        class="panel-landscape:col-span-2"
        data-testid="doc-generated-snapshot-alert"
      >
        <template v-if="isCollectionAccount">
          Cuenta de cobro archivada como PDF inmutable al emitirla. El archivo,
          sus datos contables y su ubicación son de sólo lectura; las
          observaciones privadas siguen disponibles.
        </template>
        <template v-else>
          Versión {{ documentStore.currentDocument.source_version }} archivada al enviar
          la propuesta. El PDF, el nombre y la carpeta son de sólo lectura; las
          observaciones y el historial siguen disponibles.
        </template>
      </BaseAlert>

      <BaseAlert v-if="calculatorDocument" variant="info" class="panel-landscape:col-span-2" data-testid="doc-calculator-alert">
        <p>{{ t('requirementCalculator.parametersOnly') }}</p>
        <BaseButton as="NuxtLink" variant="link" :to="localePath({ path: '/panel/requirement-calculator', query: documentStore.currentDocument.project ? { project: String(documentStore.currentDocument.project) } : {} })">{{ t('requirementCalculator.title') }}</BaseButton>
      </BaseAlert>

      <!-- El botón Guardar habilitado se lee como "puedes guardar"; esto se
           lee como "te falta guardar", y nombra qué falta. -->
      <UnsavedChangesNotice
        v-if="hasChanges"
        class="panel-landscape:col-span-2"
        :title="unsavedTitle"
        :detail="unsavedDetail"
        :message="readOnlyDocument && !editableModuleContract
          ? 'Esta versión es de sólo lectura: estos cambios no se pueden guardar y se pierden al salir.'
          : 'Si sales de esta página, se pierden. Guardar los deja registrados.'"
        :can-save="canSaveNow"
        :saving="documentStore.isUpdating"
        testid="doc-unsaved-notice"
        @save="handleSave"
        @discard="discardChanges"
      />

      <aside
        class="bg-surface rounded-xl shadow-sm border border-border-muted p-5 sm:p-6
               panel-landscape:sticky panel-landscape:top-6 panel-landscape:self-start panel-landscape:max-h-[calc(100vh-7rem)] panel-landscape:overflow-y-auto"
      >
        <div class="space-y-6">
          <div class="space-y-4">
            <h2 class="text-xs uppercase tracking-wide font-semibold text-text-muted">Identificación</h2>
            <div>
              <!-- La marca va FUERA del <label>: dentro se sumaba al nombre
                   accesible del campo ("Título Sin guardar"). -->
              <div class="flex items-center gap-2 mb-1">
                <label for="edit-title" class="block text-sm font-medium text-text-default">Título</label>
                <BaseBadge
                  v-if="isFieldDirty('title')"
                  variant="warning"
                  size="sm"
                  data-testid="doc-field-dirty-title"
                >
                  Sin guardar
                </BaseBadge>
              </div>
              <input
                id="edit-title"
                v-model="form.title"
                type="text"
                required
                :readonly="readOnlyDocument"
                class="w-full px-4 py-2.5 border border-border-default rounded-xl text-sm bg-surface text-text-default
                       focus:ring-2 focus:ring-focus-ring/30 focus:border-focus-ring outline-none"
              />
            </div>
            <div class="rounded-xl border border-border-default bg-surface-raised p-3">
              <div class="flex items-start justify-between gap-3">
                <div class="min-w-0">
                  <div class="flex items-center gap-2">
                    <p class="text-sm font-medium text-text-default">Notas</p>
                    <BaseBadge v-if="notesDirty" variant="warning" size="sm">Sin guardar</BaseBadge>
                    <BaseBadge v-else-if="hasNotes" variant="success" size="sm">Agregadas</BaseBadge>
                  </div>
                  <p class="text-xs text-text-subtle mt-1">Asunto, correo, WhatsApp y notas personalizadas.</p>
                </div>
                <BaseButton
                  type="button"
                  variant="secondary"
                  size="sm"
                  :icon-only="!readOnlyDocument"
                  :aria-label="notesActionLabel"
                  :title="notesActionLabel"
                  :disabled="lockedCuenta && !hasNotes"
                  data-testid="doc-client-note-open"
                  @click="showClientNote = true"
                >
                  <BaseActionIcon action="notes" />
                  <span v-if="readOnlyDocument">
                    {{ pdfPreviewDocument ? 'Observaciones' : 'Notas' }}
                  </span>
                </BaseButton>
              </div>
            </div>
            <div>
              <div class="flex items-center gap-2 mb-1">
                <label class="block text-sm font-medium text-text-default">Cliente</label>
                <BaseBadge
                  v-if="isFieldDirty('client')"
                  variant="warning"
                  size="sm"
                  data-testid="doc-field-dirty-client"
                >
                  Sin guardar
                </BaseBadge>
              </div>
              <ClientAutocomplete
                v-model="form.client"
                :initial-label="clientDisplayName"
                :disabled="readOnlyDocument"
                :disabled-reason="readOnlyReason"
                test-id="doc-client-autocomplete"
                allow-create
                @select="onClientSelect"
                @create-new="onCreateNewClient"
              />
              <p
                v-if="!form.client && legacyClientName"
                class="text-xs text-text-subtle mt-1"
                data-testid="doc-legacy-client-name"
              >
                Nombre guardado (texto libre): {{ legacyClientName }}
              </p>
              <!-- La relación sirve en las dos direcciones: desde el documento
                   se llega a su cliente y a su proyecto. -->
              <div
                v-if="savedClientId || savedProjectId"
                class="mt-1.5 flex flex-wrap items-center gap-x-3 gap-y-1 text-xs"
              >
                <NuxtLink
                  v-if="savedClientId"
                  data-testid="document-client-link"
                  :to="localePath({ path: '/panel/clients', query: { highlight: String(savedClientId) } })"
                  class="text-text-brand hover:underline"
                >
                  Ver cliente{{ savedClientLabel ? `: ${savedClientLabel}` : '' }}
                </NuxtLink>
                <NuxtLink
                  v-if="savedProjectId"
                  data-testid="document-project-link"
                  :to="localePath({ path: '/panel/projects', query: { highlight: String(savedProjectId) } })"
                  class="text-text-brand hover:underline"
                >
                  Ver proyecto{{ savedProjectName ? `: ${savedProjectName}` : '' }}
                </NuxtLink>
              </div>
            </div>

            <!-- Inline client creation: the clients module without leaving the form -->
            <div
              v-if="inlineClientOpen"
              class="rounded-xl border border-border-default bg-surface-raised p-4 space-y-3"
              data-testid="doc-inline-client"
            >
              <p class="text-sm font-medium text-text-default">Crear cliente nuevo</p>
              <ClientFormFields
                v-model="inlineClient"
                :errors="inlineClientErrors"
                @clear-error="inlineClientErrors = { ...inlineClientErrors, [$event]: '' }"
                testid-prefix="doc-inline-client"
                dense
              />
              <div class="flex justify-end gap-2">
                <BaseButton type="button" variant="secondary" size="sm" @click="inlineClientOpen = false">
                  Cancelar
                </BaseButton>
                <BaseButton
                  type="button"
                  variant="primary"
                  size="sm"
                  :disabled="creatingClient"
                  data-testid="doc-inline-client-save"
                  @click="createInlineClient"
                >
                  {{ creatingClient ? 'Creando...' : 'Crear cliente' }}
                </BaseButton>
              </div>
            </div>

            <div>
              <ProjectSelect
                v-model="form.project"
                :client-profile-id="form.client"
                :client-label="clientDisplayName"
                :allow-no-client="true"
                :disabled="readOnlyDocument"
                testid="doc-project-select"
                @select="onProjectSelect"
              />
              <!-- ProjectSelect dibuja su propia etiqueta, así que la marca va
                   debajo del campo en vez de al lado del rótulo. -->
              <BaseBadge
                v-if="isFieldDirty('project')"
                variant="warning"
                size="sm"
                class="mt-1"
                data-testid="doc-field-dirty-project"
              >
                Sin guardar
              </BaseBadge>
            </div>
            <DocumentStateSelector
              v-if="!isCollectionAccount && !generatedSnapshot"
              :document-id="route.params.id"
              :episodes="workflowEpisodes"
              :disabled="readOnlyDocument"
              @changed="refreshWorkflow"
              @history="showStateHistory = true"
            />
          </div>

          <hr v-if="!pdfPreviewDocument && !contractMirror" class="border-border-muted" />

          <div v-if="!pdfPreviewDocument && !contractMirror" class="space-y-4">
            <h2 class="text-xs uppercase tracking-wide font-semibold text-text-muted">Organización</h2>
            <label class="flex items-start justify-between gap-4 rounded-xl border border-border-default bg-surface-raised p-3">
              <span>
                <span class="block text-sm font-medium text-text-default">Visible en el portal del cliente</span>
                <span class="mt-0.5 block text-xs text-text-subtle">Controla la publicación sin mezclarla con el ciclo de trabajo.</span>
              </span>
              <BaseToggle
                v-model="form.is_client_visible"
                :disabled="readOnlyDocument"
                :disabled-reason="readOnlyReason"
              />
            </label>
            <!-- Una carpeta automática actual se sigue mostrando aunque ya no se
                 ofrezca como destino. -->
            <DocumentFolderSelect
              v-model="form.folder_id"
              testid="doc-folder-select"
              :disabled="readOnlyDocument"
              :disabled-reason="readOnlyReason"
            />
          </div>

          <hr class="border-border-muted" />

          <div v-if="!uploadedPdf" class="space-y-4">
            <h2 class="text-xs uppercase tracking-wide font-semibold text-text-muted">Opciones de exportación</h2>
            <div>
              <label class="block text-sm font-medium text-text-default mb-1">Idioma</label>
              <select
                v-model="form.language"
                :disabled="readOnlyDocument"
                :title="readOnlyDocument ? readOnlyReason : undefined"
                class="w-full px-4 py-2.5 border border-border-default rounded-xl text-sm bg-surface text-text-default
                       focus:ring-2 focus:ring-focus-ring/30 focus:border-focus-ring outline-none"
              >
                <option value="es">Español</option>
                <option value="en">English</option>
              </select>
            </div>
            <div class="space-y-1">
              <label
                v-for="option in coverOptions"
                :key="option.key"
                class="flex items-center gap-3 cursor-pointer py-1.5 px-1 select-none"
                :data-testid="option.testId"
              >
                <BaseToggle
                  v-model="form[option.key]"
                  :disabled="readOnlyDocument && !editableModuleContract"
                  :disabled-reason="readOnlyReason"
                />
                <span class="text-sm font-medium text-text-default">{{ option.label }}</span>
              </label>
              <!-- Traduce las casillas a páginas: sin esto, saber qué trae el
                   archivo obligaba a descargarlo. -->
              <p class="text-xs text-text-subtle pt-1 px-1" data-testid="doc-included-pages">
                El PDF incluirá: {{ includedPagesLabel }}
              </p>
              <BaseButton
                variant="secondary"
                size="sm"
                class="mt-2 w-full"
                data-testid="doc-preview-pdf"
                @click="handlePreviewPdf"
              >
                Previsualizar PDF
              </BaseButton>
            </div>
          </div>
        </div>
      </aside>

      <UploadedPdfPanel v-if="uploadedPdf" :document="documentStore.currentDocument" @pending="pendingPdfReplacement = $event" />
      <section
        v-else-if="pdfPreviewDocument"
        class="w-full max-w-4xl justify-self-center bg-surface rounded-xl shadow-sm border border-border-muted p-5 sm:p-6 flex min-w-0 flex-col"
        data-testid="doc-generated-snapshot-panel"
      >
        <div class="mb-4 flex flex-wrap items-start justify-between gap-3">
          <div>
            <p class="text-sm font-semibold text-text-default">
              {{ contractMirror
                ? 'Contrato vigente'
                : isCollectionAccount ? 'Cuenta de cobro en PDF' : 'PDF inmutable archivado' }}
            </p>
            <p class="mt-1 text-sm text-text-muted">
              {{ contractMirror
                ? 'Muestra la plantilla vigente de esta variante, sin datos de un cliente.'
                : isCollectionAccount
                  ? generatedSnapshot
                    ? 'Es el archivo definitivo creado al emitir la cuenta; no se vuelve a generar ni se puede reemplazar.'
                    : 'Esta cuenta histórica se consulta como PDF mientras se completa su archivado definitivo.'
                  : 'Esta vista conserva la versión exacta que se adjuntó al correo; no se vuelve a generar desde la propuesta actual.' }}
            </p>
          </div>
          <div class="flex flex-wrap items-center gap-2">
            <BaseButton
              variant="secondary"
              size="sm"
              data-testid="doc-generated-download"
              @click="handleDownloadPdf()"
            >
              <BaseActionIcon action="download" />
              Descargar PDF
            </BaseButton>
            <template v-if="contractMirror">
              <BaseButton
                variant="secondary"
                size="sm"
                data-testid="doc-contract-markdown-download"
                @click="handleDownloadMarkdown"
              >
                <BaseActionIcon action="download" />
                Descargar Markdown
              </BaseButton>
              <BaseButton
                variant="ghost"
                size="sm"
                data-testid="doc-contract-markdown-copy"
                @click="handleCopyContent"
              >
                <BaseActionIcon action="copy" />
                {{ copiedMarkdown ? 'Copiado' : 'Copiar Markdown' }}
              </BaseButton>
            </template>
          </div>
        </div>
        <dl v-if="contractMirror" class="mb-4 flex flex-wrap gap-4 text-sm" data-testid="doc-contract-version">
          <div><dt class="text-text-muted">Versión</dt><dd>{{ documentStore.currentDocument.contract_version }}</dd></div>
          <div><dt class="text-text-muted">Última sincronización</dt><dd>{{ formatDate(documentStore.currentDocument.contract_synced_at) }}</dd></div>
        </dl>
        <dl
          v-if="isCollectionAccount"
          class="mb-4 grid gap-3 rounded-xl border border-border-muted bg-surface-raised p-4 text-sm sm:grid-cols-2"
          data-testid="doc-collection-account-facts"
        >
          <div v-if="documentStore.currentDocument.public_number">
            <dt class="text-xs font-semibold uppercase tracking-wide text-text-subtle">Consecutivo</dt>
            <dd class="mt-1 text-text-default">{{ documentStore.currentDocument.public_number }}</dd>
          </div>
          <div v-if="documentStore.currentDocument.total != null">
            <dt class="text-xs font-semibold uppercase tracking-wide text-text-subtle">Total</dt>
            <dd class="mt-1 text-text-default">
              {{ formatMoney(documentStore.currentDocument.total, documentStore.currentDocument.currency) }}
            </dd>
          </div>
          <div v-if="documentStore.currentDocument.issue_date">
            <dt class="text-xs font-semibold uppercase tracking-wide text-text-subtle">Emisión</dt>
            <dd class="mt-1 text-text-default">{{ formatBusinessDate(documentStore.currentDocument.issue_date) }}</dd>
          </div>
          <div v-if="documentStore.currentDocument.due_date">
            <dt class="text-xs font-semibold uppercase tracking-wide text-text-subtle">Vencimiento</dt>
            <dd class="mt-1 text-text-default">{{ formatBusinessDate(documentStore.currentDocument.due_date) }}</dd>
          </div>
          <div
            v-if="documentStore.currentDocument.billing_notes"
            class="sm:col-span-2"
          >
            <dt class="text-xs font-semibold uppercase tracking-wide text-text-subtle">Notas de cobro</dt>
            <dd class="mt-1 whitespace-pre-wrap text-text-default">{{ documentStore.currentDocument.billing_notes }}</dd>
          </div>
          <div
            v-if="documentStore.currentDocument.collection_account_observations"
            class="sm:col-span-2"
          >
            <dt class="text-xs font-semibold uppercase tracking-wide text-text-subtle">Observaciones de emisión</dt>
            <dd class="mt-1 whitespace-pre-wrap text-text-default">{{ documentStore.currentDocument.collection_account_observations }}</dd>
          </div>
        </dl>
        <VatBreakdown v-if="isCollectionAccount" class="mb-4" :total="documentStore.currentDocument.total" :rate="documentStore.currentDocument.vat_rate" :tax="documentStore.currentDocument.vat_rate != null || documentStore.currentDocument.tax_total > 0 ? documentStore.currentDocument.tax_total : null" :currency="documentStore.currentDocument.currency" />
        <PdfPreviewPane
          class="h-[clamp(20rem,52vh,34rem)] min-h-0"
          :src="storedPdfSrc"
          :active="Boolean(documentStore.currentDocument)"
          error-message="El archivo archivado no está disponible. Puedes intentar descargarlo o informar el problema."
          test-id-prefix="doc-generated-pdf"
        />
      </section>

      <section
        v-else
        class="bg-surface rounded-xl shadow-sm border border-border-muted p-5 sm:p-6
               flex flex-col min-w-0"
        data-testid="doc-markdown-editor-panel"
      >
        <template v-if="editableModuleContract">
          <dl class="mb-4 flex flex-wrap gap-4 text-sm" data-testid="doc-module-contract-version">
            <div><dt class="text-text-muted">{{ t(moduleContractKey('currentVersion')) }}</dt><dd>{{ documentStore.currentDocument.contract_version }}</dd></div>
            <div><dt class="text-text-muted">{{ t(moduleContractKey('mirrorUpdated')) }}</dt><dd>{{ formatDate(documentStore.currentDocument.contract_synced_at) }}</dd></div>
          </dl>
          <BaseFormField :label="t(moduleContractKey('changeNote'))" for="doc-contract-change-note" required class="mb-4">
            <textarea id="doc-contract-change-note" v-model="form.change_note" required maxlength="4000" rows="2" class="w-full rounded-xl border border-border-default bg-surface px-3 py-2 text-sm text-text-default" data-testid="doc-contract-change-note" />
          </BaseFormField>
          <BaseAlert v-if="moduleContractConflict" variant="warning" class="mb-4" data-testid="doc-contract-conflict">
            {{ t(moduleContractKey('conflict')) }}
          </BaseAlert>
        </template>
        <DocumentEditorContent
          ref="markdownEditorRef"
          v-model="form.content_markdown"
            :format="form.text_formats['/content_markdown'] || 'markdown'"
            @update:format="form.text_formats['/content_markdown'] = $event"
          textarea-id="edit-markdown"
          label="Contenido Markdown"
          placeholder="# Contenido del documento..."
          :theme="form.template_style"
        >
          <template #tools>
            <BaseButton
              type="button"
              variant="ghost"
              size="sm"
              :disabled="!form.content_markdown.trim()"
              disabled-reason="Agrega contenido Markdown antes de copiarlo."
              @click="handleCopyContent"
            >
              <BaseActionIcon action="copy" />
              {{ copiedMarkdown ? 'Copiado' : 'Copiar' }}
            </BaseButton>
            <BaseButton
              type="button"
              variant="ghost"
              size="sm"
              @click="handlePasteContent"
            >
              <BaseActionIcon action="paste" />
              {{ pastedMarkdown ? 'Pegado' : 'Pegar' }}
            </BaseButton>
            <BaseSegmented
              v-model="form.template_style"
              size="sm"
              :options="templateStyleOptions"
              aria-label="Estilo de plantilla"
            />
            <BaseButton variant="secondary" size="sm" :disabled="!form.content_markdown.trim()" disabled-reason="Agrega contenido Markdown antes de abrir la vista completa." @click="showFullPreview = true">
              <BaseActionIcon action="enter-fullscreen" />
              Vista completa
            </BaseButton>
          </template>
        </DocumentEditorContent>
      </section>
    </form>
    </EntityHistoryTabs>

    <DocumentClientNoteModal
      v-model="showClientNote"
      :document-id="route.params.id"
      :subject="form.client_email_subject"
      :email-body="form.client_email_body"
      :whatsapp-message="form.client_whatsapp_message"
      :custom-notes="form.client_custom_notes"
      :textFormats="form.text_formats"
      :notes="normalizedNotes"
      :immutable-content="pdfPreviewDocument || contractMirror"
      :saving="documentStore.isUpdating"
      @submit="saveClientNote"
      @workflow-changed="refreshObservationWorkflow"
    />

    <DocumentStateHistoryModal
      v-if="!isCollectionAccount"
      v-model="showStateHistory"
      :document-id="route.params.id"
      :readonly="generatedSnapshot"
      @changed="refreshWorkflow"
    />

    <MarkdownPreviewModal
      v-model="showFullPreview"
      :title="form.title || 'Vista previa'"
      contained
    >
      <DocumentMarkdownBody
        v-if="form.content_markdown.trim()"
        :markdown="form.content_markdown"
        :format="form.text_formats?.['/content_markdown'] || 'markdown'"
        variant="full"
        :theme="form.template_style"
        class="max-w-4xl mx-auto"
      />
      <div v-else class="flex items-center justify-center h-full text-sm text-text-subtle">
        No hay contenido para mostrar.
      </div>
    </MarkdownPreviewModal>

    <!-- El PDF de verdad, el mismo que entrega la descarga: es lo único que
         muestra las portadas, que la vista previa de markdown no rinde. -->
    <DocumentPdfPreviewModal
      v-model="showPdfPreview"
      :document-id="route.params.id"
      :title="form.title || 'Vista previa del PDF'"
      :template-style="form.template_style"
      :version="documentStore.currentDocument?.updated_at || ''"
      :cover-options="savedCoverOptions"
    />

    <DocumentThreadModal
      v-model="showThreadModal"
      :document="documentStore.currentDocument"
      @saved="handleThreadSaved"
    />

    <!-- Las tres salidas del guard: [Seguir editando] [Salir sin guardar]
         [Guardar y salir]. Sin este modal el guard abriría un diálogo que
         nadie renderiza y la navegación se bloquearía en silencio. -->
    <ConfirmModal
      v-model="confirmState.open"
      :title="confirmState.title"
      :message="confirmState.message"
      :confirm-text="confirmState.confirmText"
      :cancel-text="confirmState.cancelText"
      :variant="confirmState.variant"
      :require-type-text="confirmState.requireTypeText"
      :hide-cancel="confirmState.hideCancel"
      :secondary-text="confirmState.secondaryText"
      :secondary-variant="confirmState.secondaryVariant"
      :secondary-hint="confirmState.secondaryHint"
      :fit-actions="confirmState.fitActions"
      :size="confirmState.fitActions ? 'lg' : 'md'"
      :loading="confirmState.busy"
      @confirm="handleConfirmed"
      @secondary="handleSecondaryAction"
      @cancel="handleCancelled"
    />
  </div>
</template>

<script setup>
import DashboardRadarDestination from '~/components/panel/dashboard/DashboardRadarDestination.vue';
import ProposalSharedDocuments from '~/components/BusinessProposal/admin/ProposalSharedDocuments.vue';
import ProposalSharedBinary from '~/components/BusinessProposal/admin/ProposalSharedBinary.vue';
import VatBreakdown from '~/components/accounting/VatBreakdown.vue';
import UploadedPdfPanel from '~/components/panel/documents/UploadedPdfPanel.vue';
import EntityHistoryTabs from '~/components/history/EntityHistoryTabs.vue';
import { reactive, ref, computed, onMounted, nextTick } from 'vue';
import MarkdownPreviewModal from '~/components/panel/documents/MarkdownPreviewModal.vue';
import DocumentPdfPreviewModal from '~/components/panel/documents/DocumentPdfPreviewModal.vue';
import PdfPreviewPane from '~/components/base/PdfPreviewPane.vue';
import DocumentMarkdownBody from '~/components/panel/documents/DocumentMarkdownBody.vue';
import DocumentEditorContent from '~/components/panel/documents/DocumentEditorContent.vue';
import DocumentClientNoteModal from '~/components/panel/documents/DocumentClientNoteModal.vue';
import DocumentFolderSelect from '~/components/panel/documents/DocumentFolderSelect.vue';
import DocumentStateHistoryModal from '~/components/panel/documents/DocumentStateHistoryModal.vue';
import DocumentStateList from '~/components/panel/documents/DocumentStateList.vue';
import DocumentStateSelector from '~/components/panel/documents/DocumentStateSelector.vue';
import DocumentThreadModal from '~/components/panel/documents/DocumentThreadModal.vue';
import ClientAutocomplete from '~/components/ui/ClientAutocomplete.vue';
import ProjectSelect from '~/components/accounting/ProjectSelect.vue';
import ClientFormFields from '~/components/clients/ClientFormFields.vue';
import UnsavedChangesNotice from '~/components/panel/UnsavedChangesNotice.vue';
import { clientFieldErrors, clientFormPayload, emptyClientForm } from '~/utils/billingCode';
import { useProposalClientsStore } from '~/stores/proposal_clients';
import { useClientProjectCascade } from '~/composables/useClientProjectCascade';
import { usePanelRefresh } from '~/composables/usePanelRefresh';
import { usePanelNotify } from '~/composables/usePanelNotify';
import { useUnsavedGuard } from '~/composables/useUnsavedGuard';
import { joinEs } from '~/utils/spanishList';
import { describeIncludedPages } from '~/utils/documentCoverPages';
import { documentReturnLabel, resolveDocumentReturn } from '~/utils/documentReturnNavigation';
import { formatDate as formatBusinessDate, formatDateTime } from '~/utils/formatDate';
import { formatMoney } from '~/utils/formatMoney';
import { downloadBlob } from '~/utils/downloadFile';

const localePath = useLocalePath();
const route = useRoute();
const router = useRouter();
definePageMeta({ layout: 'admin', middleware: ['admin-auth'] });
const { t } = useI18n();

const documentStore = useDocumentStore();
const folderStore = useDocumentFolderStore();
const stateStore = useDocumentStateStore();
const clientsStore = useProposalClientsStore();
const notify = usePanelNotify();
const returnNavigation = computed(() => resolveDocumentReturn(
  route.query.from,
  router,
  localePath('/panel/documents'),
));
const returnTarget = computed(() => returnNavigation.value.target);
const returnLabel = computed(() => documentReturnLabel({
  hasOrigin: returnNavigation.value.hasOrigin,
  query: returnNavigation.value.query,
  folderById: (id) => folderStore.folderById(id),
}));
const loadError = ref(false);
// El store guarda el último documento que se abrió: puede ser otro, o este mismo como estaba en la visita anterior.
// Bajo esta dirección se ve sólo el suyo, y recién cuando se leyó en esta visita.
const loaded = ref(false);
const openDocument = computed(() => (
  loaded.value && String(documentStore.currentDocument?.id) === String(route.params.id) ? documentStore.currentDocument : null
));
// Requisito 6: an issued cuenta is a fact — read-only here, forever.
const lockedCuenta = ref(false);
const generatedSnapshot = ref(false);
const pendingPdfReplacement = ref(null);
const uploadedPdf = computed(() => documentStore.currentDocument?.content_format === 'pdf');
// Proposal mirrors stay read-only; program contracts use their versioned writer.
const contractMirror = ref(false);
const loadedContractEtag = ref('');
const moduleContractConflict = ref(false);
const editableModuleContract = computed(() => contractMirror.value
  && ['building_with_us', 'building_on_demand'].includes(documentStore.currentDocument?.contract_variant)
  && documentStore.currentDocument?.content_editable === true);
const moduleContractPath = computed(() => documentStore.currentDocument?.contract_variant === 'building_with_us'
  ? '/panel/building-with-us?tab=contract' : '/panel/cells?tab=contract');
const moduleContractKey = (key) => `${documentStore.currentDocument?.contract_variant === 'building_with_us' ? 'buildingWithUsAdmin' : 'buildingOnDemandAdmin'}.contract.${key}`;
const calculatorDocument = computed(() => Boolean(documentStore.currentDocument?.calculator));
const readOnlyDocument = computed(
  () => calculatorDocument.value || Boolean(documentStore.currentDocument?.proposal_source) || lockedCuenta.value || generatedSnapshot.value || contractMirror.value,
);
const pdfPreviewDocument = computed(
  () => generatedSnapshot.value || lockedCuenta.value || (contractMirror.value && !editableModuleContract.value),
);
const readOnlyReason = computed(() => {
  if (calculatorDocument.value) return t('requirementCalculator.parametersOnly');
  if (documentStore.currentDocument?.proposal_source) {
    return 'Este documento comparte su fuente con la propuesta. Edita la fuente o prepara un adjunto en borrador para confirmar otra versión.';
  }
  if (contractMirror.value) {
    if (editableModuleContract.value) return t(moduleContractKey('protectedMetadata'));
    return 'Este es el contrato vigente: se consulta y se descarga aquí; su contenido se mantiene sincronizado con la plantilla de esta variante.';
  }
  if (generatedSnapshot.value) {
    if (lockedCuenta.value) {
      return 'Esta cuenta de cobro conserva el PDF emitido y sólo permite gestionar observaciones privadas.';
    }
    return 'Esta versión archivada es de sólo lectura; las observaciones y el historial siguen disponibles.';
  }
  if (lockedCuenta.value) {
    return 'Esta cuenta de cobro ya fue emitida. Anúlala y crea una nueva para cambiar sus datos.';
  }
  return '';
});
const clientDisplayName = ref('');
// El nombre libre heredado sigue existiendo (lo lee el PDF); se muestra como
// referencia mientras el documento no tenga cliente relacional.
const legacyClientName = ref('');
const inlineClientOpen = ref(false);
const inlineClient = ref(emptyClientForm());
const inlineClientErrors = ref({});
const creatingClient = ref(false);
// Los enlaces apuntan a lo GUARDADO, no a una selección sin guardar.
const savedClientId = ref(null);
const savedClientLabel = ref('');
const savedProjectId = ref(null);
const savedProjectName = ref('');
const documentActionsRef = ref(null);
const isDownloading = ref(false);
const showFullPreview = ref(false);
const showPdfPreview = ref(false);
const showClientNote = ref(false);
const showStateHistory = ref(false);
const showThreadModal = ref(false);
const workflowEpisodes = ref([]);
const normalizedNotes = ref([]);
const confirmedObservationChanges = new Map();
let confirmedObservationDocumentId;
let observationRevision = 0;
const copiedMarkdown = ref(false);
const documentCommunications = ref({ count: 0, results: [] });
const documentEmailUsage = ref({ count: 0, results: [] });
const pastedMarkdown = ref(false);
const markdownEditorRef = ref(null);

const form = reactive({
  title: '',
  client: null,
  project: null,
  language: 'es',
  include_portada: true,
  include_subportada: true,
  include_contraportada: true,
  is_client_visible: false,
  content_markdown: '',
  client_email_subject: '',
  client_email_body: '',
  text_formats: {},
  client_whatsapp_message: '',
  client_custom_notes: [],
  folder_id: null,
  template_style: 'professional',
  change_note: '',
});

function formatDate(value) {
  return formatDateTime(value, { fallback: '' });
}

// Nombres sin artículo: se encadenan como los encadenaría una persona
// ("cliente y proyecto sin guardar").
const FIELD_LABELS = {
  change_note: 'motivo del cambio contractual',
  pdf_replacement: 'reemplazo de PDF',
  title: 'título',
  client: 'cliente',
  project: 'proyecto',
  language: 'idioma',
  include_portada: 'portada',
  include_subportada: 'subportada',
  include_contraportada: 'contraportada',
  is_client_visible: 'visibilidad en portal',
  content_markdown: 'contenido',
  client_email_subject: 'asunto del correo',
  client_email_body: 'correo para el cliente',
  client_whatsapp_message: 'WhatsApp para el cliente',
  client_custom_notes: 'notas adicionales',
  folder_id: 'carpeta',
  template_style: 'estilo de plantilla',
};

const NOTE_FIELDS = [
  'client_email_subject',
  'client_email_body',
  'client_whatsapp_message',
  'client_custom_notes',
];

// Se desestructura para que los refs queden como bindings de primer nivel: a
// través del objeto (`guard.hasChanges`) el template no los desenvuelve.
const {
  hasChanges,
  isFieldDirty,
  dirtyLabels,
  unsavedTitle,
  unsavedDetail,
  canSaveNow,
  commit: commitBaseline,
  beginSave,
  guardedReload,
  guardedExport,
  discardChanges,
  confirmState,
  handleConfirmed,
  handleSecondaryAction,
  handleCancelled,
} = useUnsavedGuard({
  snapshot: () => ({ ...form, pdf_replacement: pendingPdfReplacement.value }),
  labels: FIELD_LABELS,
  save: handleSave,
  // Una cuenta de cobro emitida no se guarda: el backend contesta 400
  // collection_account_locked. Ofrecer "Guardar y salir" ahí sería mentir.
  canSave: () => (!readOnlyDocument.value || editableModuleContract.value) && !pendingPdfReplacement.value
    && (!editableModuleContract.value || Boolean(form.change_note.trim())),
  blockedReason: 'Resuelve los cambios pendientes de PDF o las restricciones del documento antes de guardar.',
  reload: reloadDocument,
});

const saveBlockReasons = computed(() => [
  pendingPdfReplacement.value ? t('documentPdf.savePdfFirst') : '',
  lockedCuenta.value
    ? 'Esta cuenta de cobro ya fue emitida. Anúlala y crea una nueva para modificarla.'
    : '',
  generatedSnapshot.value
    ? 'Esta versión conserva el PDF exacto enviado y no se puede modificar.'
    : '',
  contractMirror.value && !editableModuleContract.value
    ? 'Este es el contrato vigente y no se edita desde el Gestor.'
    : '',
  editableModuleContract.value && !form.change_note.trim() ? t(moduleContractKey('changeNoteRequired')) : '',
  !hasChanges.value ? 'No hay cambios por guardar.' : '',
].filter(Boolean));

const headerClientLabel = computed(() => clientDisplayName.value || legacyClientName.value);
const documentLocationSegments = computed(() => {
  const document = documentStore.currentDocument;
  if (!document) return [];
  const scopeQuery = document.is_archived ? { scope: 'archived' } : {};
  const locationTarget = (folder) => localePath({
    path: '/panel/documents',
    query: { ...scopeQuery, folder: String(folder) },
  });
  const rootTarget = locationTarget('root');
  const segments = [{ label: 'Documentos', to: rootTarget }];
  if (document.folder == null) {
    return [
      ...segments,
      { label: 'Sin carpeta', to: locationTarget('none') },
    ];
  }

  const folderId = Number(document.folder);
  const ancestors = Number.isFinite(folderId)
    ? folderStore.ancestorsOf(folderId)
    : [];
  const folderSegments = ancestors
    .filter((folder) => folder.name)
    .map((folder) => ({
      label: folder.name,
      to: locationTarget(folder.id),
    }));
  if (!folderSegments.length) {
    folderSegments.push({
      label: document.folder_name || 'Ubicación no disponible',
      to: locationTarget(document.folder),
    });
  }
  return [...segments, ...folderSegments];
});
const documentLocationPath = computed(
  () => documentLocationSegments.value.map((segment) => segment.label).join(' / '),
);
const isCollectionAccount = computed(
  () => documentStore.currentDocument?.document_type_code === 'collection_account',
);
const storedPdfSrc = computed(() => {
  const id = documentStore.currentDocument?.id;
  if (!id) return '';
  const version = documentStore.currentDocument?.updated_at || '';
  return `/api/documents/${id}/pdf/?inline=1&v=${encodeURIComponent(version)}`;
});

const hasNotes = computed(() => [
  form.client_email_subject,
  form.client_email_body,
  form.client_whatsapp_message,
].some((value) => value.trim())
  || form.client_custom_notes.length > 0
  || normalizedNotes.value.length > 0);

const notesActionLabel = computed(() => {
  if (pdfPreviewDocument.value) return 'Gestionar observaciones privadas';
  if (readOnlyDocument.value) return 'Ver notas';
  return hasNotes.value ? 'Editar notas' : 'Agregar notas';
});

const notesDirty = computed(() => NOTE_FIELDS.some((field) => isFieldDirty(field)));

function assignClientNote(note) {
  form.client_email_subject = note.subject;
  form.client_email_body = note.emailBody;
  form.text_formats = { ...form.text_formats, ...note.textFormats };
  form.client_whatsapp_message = note.whatsappMessage;
  form.client_custom_notes = note.customNotes;
}

function isActiveObservationForDocument(note, documentId) {
  return note?.id != null && !note.deleted_at && String(note.document ?? documentId) === documentId;
}

function isLaterObservationVersion(value, reference) {
  const current = Date.parse(value);
  const confirmed = Date.parse(reference);
  if (current !== confirmed) return current > confirmed;

  // Django conserva microsegundos y Date.parse sólo conserva milisegundos.
  const remainder = (version) => (version.match(/\.(\d+)(?:Z|[+-]\d{2}:\d{2})$/)?.[1] ?? '')
    .padEnd(6, '0').slice(3, 6);
  return remainder(value) > remainder(reference);
}

function reflectsObservationChange(note, change) {
  const confirmed = change.note;
  if (!confirmed) return !note || isLaterObservationVersion(note.updated_at, change.deletedAt);
  if (!note || note.created_by !== confirmed.created_by) return false;
  if (isLaterObservationVersion(note.updated_at, confirmed.updated_at)) return true;

  const fields = ['title', 'content', 'episode', 'status', 'resolution_note'];
  return fields.every(field => note[field] === confirmed[field])
    && note.text_formats?.['/content'] === confirmed.text_formats?.['/content'];
}

function applyObservationReadback(detail, documentId, revisionAtRequest) {
  if (
    revisionAtRequest !== observationRevision
    || documentId !== String(route.params.id)
    || documentId !== String(detail.id)
    || !Array.isArray(detail.notes)
  ) return;

  const notes = detail.notes.filter(note => isActiveObservationForDocument(note, documentId));
  if (confirmedObservationDocumentId === documentId && confirmedObservationChanges.size) {
    const readback = new Map(notes.map(note => [String(note.id), note]));
    const reflectsChanges = [...confirmedObservationChanges].every(
      ([id, confirmed]) => reflectsObservationChange(readback.get(id), confirmed),
    );
    if (!reflectsChanges) return;
    // Conserva la marca de baja hasta recibir una versión activa posterior del mismo ID.
    for (const [id, change] of confirmedObservationChanges) {
      if (change.note || !change.deletedAt || readback.has(id)) confirmedObservationChanges.delete(id);
    }
  }
  normalizedNotes.value = notes;
}

function refreshObservationWorkflow({ documentId, upserted, deletedIds, deletedAt }) {
  const id = String(documentId);
  if (id !== String(route.params.id)) return;
  if (confirmedObservationDocumentId !== id) {
    confirmedObservationDocumentId = id;
    confirmedObservationChanges.clear();
  }

  const notesById = new Map(normalizedNotes.value
    .filter(note => isActiveObservationForDocument(note, id))
    .map(note => [String(note.id), note]));
  for (const noteId of deletedIds) {
    const key = String(noteId);
    notesById.delete(key);
    confirmedObservationChanges.set(key, { deletedAt });
  }
  for (const note of upserted) {
    if (!isActiveObservationForDocument(note, id)) continue;
    const key = String(note.id);
    notesById.set(key, note);
    confirmedObservationChanges.set(key, { note });
  }
  normalizedNotes.value = [...notesById.values()]
    .sort((left, right) => left.order - right.order || left.id - right.id);
  return refreshWorkflow();
}

async function refreshWorkflow() {
  const documentId = String(route.params.id);
  const revisionAtRequest = ++observationRevision;
  const result = await documentStore.fetchDocument(documentId, { refresh: true });
  if (
    !result.success || !result.data
    || revisionAtRequest !== observationRevision
    || documentId !== String(route.params.id)
    || documentId !== String(result.data.id)
  ) return;
  workflowEpisodes.value = Array.isArray(result.data.active_states)
    ? result.data.active_states
    : [];
  applyObservationReadback(result.data, documentId, revisionAtRequest);
}

function notePayload(note) {
  return {
    client_email_subject: note.subject,
    client_email_body: note.emailBody,
    text_formats: { ...form.text_formats, ...note.textFormats },
    client_whatsapp_message: note.whatsappMessage,
    client_custom_notes: note.customNotes,
  };
}

function notifySaveError(result, title = 'No se pudo guardar el documento') {
  if (editableModuleContract.value && result.code === 'STALE_VERSION') {
    moduleContractConflict.value = true;
  }
  if (result.code === 'collection_account_locked') {
    lockedCuenta.value = true;
    notify.error({ title: 'Documento emitido', detail: result.message });
    return;
  }
  if (result.code === 'generated_snapshot_read_only') {
    generatedSnapshot.value = true;
    notify.error({ title: 'Versión archivada', detail: result.message });
    return;
  }
  const fieldDetail = result.fieldErrors
    ? Object.entries(result.fieldErrors).map(([key, value]) => `${key}: ${value}`).join(' · ')
    : '';
  notify.error({
    title,
    detail: fieldDetail || result.message,
  });
}

async function saveClientNote(note) {
  const result = await documentStore.updateDocument(route.params.id, notePayload(note), { refreshDetail: true });
  if (!result.success) {
    notifySaveError(result, 'No se pudieron guardar las notas');
    return;
  }
  assignClientNote(note);
  commitBaseline(NOTE_FIELDS);
  showClientNote.value = false;
  notify.success({
    title: 'Notas guardadas',
    detail: 'Los cambios quedaron guardados en el documento.',
    duration: 6000,
  });
}

const { onClientSelect, onProjectSelect } = useClientProjectCascade(
  form,
  clientDisplayName,
);

function onCreateNewClient(typedName) {
  inlineClientOpen.value = true;
  inlineClient.value = { ...emptyClientForm(), name: typedName || '' };
  inlineClientErrors.value = {};
}

async function createInlineClient() {
  creatingClient.value = true;
  const result = await clientsStore.createClient(clientFormPayload(inlineClient.value));
  creatingClient.value = false;
  inlineClientErrors.value = clientFieldErrors(result.errors);
  if (result.success && result.data?.id) {
    inlineClientOpen.value = false;
    onClientSelect(result.data);
  } else if (!Object.keys(inlineClientErrors.value).length) {
    notify.error(result.errors?.message || result.errors?.error
      || 'No se pudo crear el cliente. Verifica los datos e intenta nuevamente.');
  }
}

function applyAssociationSnapshot(data) {
  savedClientId.value = data.client ?? null;
  savedClientLabel.value = data.client_display_name || '';
  savedProjectId.value = data.project ?? null;
  savedProjectName.value = data.project_name || '';
  legacyClientName.value = data.client_name || '';
}

const coverOptions = [
  { key: 'include_portada', label: 'Incluir portada', testId: 'doc-cover-portada' },
  { key: 'include_subportada', label: 'Incluir subportada', testId: 'doc-cover-subportada' },
  { key: 'include_contraportada', label: 'Incluir contraportada', testId: 'doc-cover-contraportada' },
];

// Las casillas dicen qué se incluye; esto dice qué va a salir, en el orden en
// que sale. Se lee del formulario vivo, así el efecto de desmarcar una casilla
// se ve antes de guardar (el PDF, en cambio, se arma con lo guardado).
const includedPagesLabel = computed(() => describeIncludedPages(form));

// La vista previa muestra el PDF GUARDADO: su encabezado tiene que describir
// esa configuración, no la de la pantalla, o volvería a prometer algo que el
// archivo no cumple.
const savedCoverOptions = computed(() => {
  const saved = documentStore.currentDocument || {};
  return {
    include_portada: saved.include_portada,
    include_subportada: saved.include_subportada,
    include_contraportada: saved.include_contraportada,
  };
});

const templateStyleOptions = [
  { value: 'friendly', label: 'Amigable', testId: 'doc-style-friendly' },
  { value: 'professional', label: 'Profesional', testId: 'doc-style-professional' },
];

async function handleCopyContent() {
  try {
    await navigator.clipboard.writeText(form.content_markdown);
    copiedMarkdown.value = true;
    setTimeout(() => { copiedMarkdown.value = false; }, 2000);
  } catch {
    notify.error({
      title: 'No se pudo copiar al portapapeles',
      detail: 'Tu navegador bloqueó el acceso al portapapeles.',
    });
  }
}

async function handlePasteContent() {
  try {
    const pasted = await navigator.clipboard.readText();
    if (!pasted) return;
    markdownEditorRef.value.insertAtCursor(pasted);
    pastedMarkdown.value = true;
    setTimeout(() => { pastedMarkdown.value = false; }, 2000);
  } catch {
    notify.error({
      title: 'No se pudo pegar desde el portapapeles',
      detail: 'Tu navegador bloqueó el acceso al portapapeles.',
    });
  }
}

async function handleUnarchive() {
  const id = documentStore.currentDocument?.id;
  if (!id) return;
  const result = await documentStore.unarchiveDocument(id);
  if (result.success) {
    notify.success({ title: 'Documento restaurado' });
    await documentStore.fetchDocument(id, { refresh: true });
  } else {
    notify.error({ title: 'No se pudo restaurar el documento', detail: result.message });
  }
}

function handleThreadSaved({ thread }) {
  if (!documentStore.currentDocument) return;
  documentStore.currentDocument = {
    ...documentStore.currentDocument,
    thread_summary: thread
      ? {
        id: thread.id,
        title: thread.title,
        document_count: thread.document_count,
      }
      : null,
  };
}

function handleSharedSourceUpdated(source) {
  const document = documentStore.currentDocument;
  if (!document || source?.document_id !== document.id) return;
  // The source endpoint returns the same summary used by the detail serializer.
  // A full reload would unmount the editor and discard its selected File.
  documentStore.currentDocument = { ...document, proposal_source: source };
}

/** Los campos del formulario, como quedaron guardados en el servidor. */
function savedFields(data) {
  return {
    title: data.title || '',
    client: data.client ?? null,
    project: data.project ?? null,
    language: data.language || 'es',
    include_portada: data.include_portada !== undefined ? data.include_portada : true,
    include_subportada: data.include_subportada !== undefined ? data.include_subportada : true,
    include_contraportada: data.include_contraportada !== undefined ? data.include_contraportada : true,
    is_client_visible: Boolean(data.is_client_visible),
    content_markdown: data.content_markdown || '',
    client_email_subject: data.client_email_subject || '',
    client_email_body: data.client_email_body || '',
    text_formats: { ...data.text_formats },
    client_whatsapp_message: data.client_whatsapp_message || '',
    client_custom_notes: Array.isArray(data.client_custom_notes)
      ? data.client_custom_notes.map((note) => ({ ...note }))
      : [],
    folder_id: data.folder || null,
    template_style: data.template_style || 'professional',
  };
}

/**
 * Deja sólo lo que cambió en esta pantalla. Lo demás pudo cambiarlo otra
 * persona, o un conector, desde que se abrió el documento: mandarlo lo pisaría.
 */
function onlyChanged(payload) {
  const changed = new Set(Object.keys(payload).filter(isFieldDirty));
  // El servidor resuelve cliente, proyecto y carpeta como una sola decisión, y
  // el texto viaja con el formato en que se escribió.
  const association = ['client', 'project', 'folder_id'];
  if (association.some((key) => changed.has(key))) association.forEach((key) => changed.add(key));
  if (changed.has('content_markdown')) changed.add('text_formats');
  return Object.fromEntries(Object.entries(payload).filter(([key]) => changed.has(key)));
}

async function reloadDocument() {
  const id = route.params.id;
  const revisionAtRequest = ++observationRevision;
  loadError.value = false;
  const opening = documentStore.fetchDocument(id);
  const theRest = Promise.all([
    folderStore.fetchFolders(),
    stateStore.fetchCatalog(),
    documentStore.fetchDocumentCommunications(id),
    documentStore.fetchDocumentEmailUsage(id),
  ]);
  // The form is filled as soon as the document arrives: what is typed while the rest answers stays.
  const result = await opening;
  if (result.success && result.data) {
    Object.assign(form, savedFields(result.data));
    clientDisplayName.value = result.data.client_display_name || '';
    applyAssociationSnapshot(result.data);
    workflowEpisodes.value = Array.isArray(result.data.active_states)
      ? result.data.active_states
      : [];
    applyObservationReadback(result.data, String(id), revisionAtRequest);
    lockedCuenta.value = (
      result.data.document_type_code === 'collection_account'
      && result.data.commercial_status !== 'draft'
    );
    generatedSnapshot.value = Boolean(result.data.is_generated_snapshot);
    contractMirror.value = Boolean(result.data.is_contract_mirror);
    loadedContractEtag.value = result.data.etag || '';
    moduleContractConflict.value = false;
    form.change_note = '';
    commitBaseline();
    loaded.value = true;
  } else {
    loadError.value = true;
  }
  const [, , usageResult, emailUsageResult] = await theRest;
  documentCommunications.value = usageResult.success
    ? usageResult.data
    : { count: 0, results: [] };
  documentEmailUsage.value = emailUsageResult.success
    ? emailUsageResult.data
    : { count: 0, results: [] };
}

onMounted(reloadDocument);
// El refresh global vuelve a pedir el documento y pisa el formulario sin
// avisar: se registra la versión que pregunta primero. `onMounted` y el botón
// "Reintentar" siguen llamando al crudo — ahí no hay nada que perder.
usePanelRefresh(guardedReload);

async function handleSave() {
  if (pendingPdfReplacement.value) {
    notify.error({ title: t('documentPdf.savePdfFirst') });
    return false;
  }
  let payload = {
    title: form.title.trim(),
    // Con null incluido: es lo que permite desvincular.
    client: form.client ?? null,
    project: form.project ?? null,
    language: form.language,
    include_portada: form.include_portada,
    include_subportada: form.include_subportada,
    include_contraportada: form.include_contraportada,
    is_client_visible: form.is_client_visible,
    content_markdown: form.content_markdown,
    client_email_subject: form.client_email_subject,
    client_email_body: form.client_email_body,
    text_formats: { ...form.text_formats },
    client_whatsapp_message: form.client_whatsapp_message,
    client_custom_notes: form.client_custom_notes,
    folder_id: form.folder_id,
    template_style: form.template_style,
  };

  if (uploadedPdf.value) {
    ['content_markdown', 'include_portada', 'include_subportada', 'include_contraportada', 'template_style'].forEach((key) => delete payload[key]);
  }
  if (editableModuleContract.value) {
    payload = {
      content_markdown: form.content_markdown,
      if_match: loadedContractEtag.value,
      change_note: form.change_note.trim(),
      include_portada: form.include_portada,
      include_subportada: form.include_subportada,
      include_contraportada: form.include_contraportada,
      template_style: form.template_style,
      text_formats: { '/content_markdown': form.text_formats['/content_markdown'] || 'markdown_html_v1' },
    };
  } else {
    payload = onlyChanged(payload);
  }

  // Se capturan ANTES de guardar: guardar limpia la lista, y se puede seguir
  // escribiendo mientras el servidor contesta.
  const savedLabels = [...dirtyLabels.value];
  const settleSave = beginSave();

  const result = await documentStore.updateDocument(route.params.id, payload, { refreshDetail: true });
  if (result.success) {
    settleSave();
    if (editableModuleContract.value) {
      loadedContractEtag.value = result.data?.etag || loadedContractEtag.value;
      // El motivo es de este guardado y se vacía; el que se escribió mientras tanto es del siguiente.
      const nextNote = isFieldDirty('change_note') ? form.change_note : '';
      form.change_note = '';
      commitBaseline(['change_note']);
      form.change_note = nextNote;
      moduleContractConflict.value = false;
    }
    if (result.data && !result.refreshFailed) {
      // Lo que no se tocó acá muestra lo que hay guardado, aunque lo haya cambiado otra persona.
      const saved = savedFields(result.data);
      const untouched = Object.keys(saved).filter((key) => !(key in payload) && !isFieldDirty(key));
      untouched.forEach((key) => { form[key] = saved[key]; });
      commitBaseline(untouched);
      applyAssociationSnapshot(result.data);
      if (!isFieldDirty('client')) clientDisplayName.value = result.data.client_display_name || clientDisplayName.value;
    }
    // Confirmar QUÉ se guardó, no sólo que algo se guardó: sin eso la duda
    // pasa al otro lado —no se sabe si guardó o si el aviso sólo desapareció—.
    notify.success({
      title: 'Documento guardado',
      detail: savedLabels.length ? `Se guardó: ${joinEs(savedLabels)}.` : '',
      duration: 6000,
    });
    return true;
  }
  // The server is the truth: the cuenta may have been issued in another tab.
  notifySaveError(result);
  // Sin re-fijar la baseline a propósito: un guardado fallido deja el aviso
  // puesto y, desde el guard de salida, bloquea la navegación.
  return false;
}

const downloadItems = computed(() => {
  if (uploadedPdf.value) return [{ action: 'download', label: t('documentPdf.download'), onClick: () => handleDownloadPdf() }];
  if (contractMirror.value) {
    return [
      { action: 'download', label: 'Descargar PDF', onClick: () => handleDownloadPdf() },
      { action: 'download', label: 'Descargar Markdown', onClick: () => handleDownloadMarkdown() },
      { action: 'copy', label: 'Copiar Markdown', onClick: () => handleCopyContent() },
    ];
  }
  if (lockedCuenta.value) {
    return [{ action: 'download', label: 'Descargar cuenta de cobro', onClick: () => handleDownloadPdf() }];
  }
  if (generatedSnapshot.value) {
    return [{ action: 'download', label: 'Descargar versión archivada', onClick: () => handleDownloadPdf() }];
  }
  return [
    { action: 'download', label: 'Descargar PDF · Amigable', onClick: () => handleDownloadPdf('friendly') },
    { action: 'download', label: 'Descargar PDF · Profesional', onClick: () => handleDownloadPdf('professional') },
  ];
});

async function restorePdfActionFocus(documentId, closingDialog) {
  await nextTick();
  const actions = documentActionsRef.value;
  const trigger = actions?.querySelector('button[aria-haspopup="menu"]');
  if (route.params.id !== documentId || confirmState.value.open || !trigger?.isConnected || trigger.disabled) {
    return;
  }

  const { activeElement, body } = trigger.ownerDocument;
  // Escape puede devolver el foco al menú mientras termina su transición.
  const closingMenu = trigger.getAttribute('aria-expanded') === 'false'
    && actions.contains(activeElement?.closest('[role="menu"]'));
  // Si el usuario enfocó otro control durante la descarga, se respeta.
  if (!activeElement || activeElement === body || closingMenu || closingDialog?.contains(activeElement)) {
    trigger.focus({ preventScroll: true });
  }
}

async function handleDownloadPdf(template = null) {
  // El archivo lo arma el servidor con lo guardado: con cambios en pantalla
  // hay que decidir primero cuál de las dos versiones se descarga.
  const documentId = route.params.id;
  const restoreFocus = hasChanges.value;
  const canDownload = await guardedExport('download');
  const closingDialog = restoreFocus ? document.activeElement?.closest('[role="dialog"]') : null;
  if (!canDownload) {
    if (restoreFocus) await restorePdfActionFocus(documentId, closingDialog);
    return;
  }

  isDownloading.value = true;
  try {
    const result = await documentStore.downloadPdf(
      documentId, form.title || 'document', template, { retryOnNetworkError: true });
    if (!result.success) {
      notify.error({ title: 'No se pudo descargar el PDF', detail: result.message });
    }
  } finally {
    isDownloading.value = false;
    if (restoreFocus) await restorePdfActionFocus(documentId, closingDialog);
  }
}

async function handlePreviewPdf() {
  if (!(await guardedExport('preview'))) return;
  showPdfPreview.value = true;
}

function handleDownloadMarkdown() {
  // The contract window's Markdown is the live draft the server sent.
  const blob = new Blob([form.content_markdown || ''], { type: 'text/markdown;charset=utf-8' });
  downloadBlob(blob, `${documentStore.currentDocument?.slug || 'contrato-vigente'}.md`);
}
</script>
