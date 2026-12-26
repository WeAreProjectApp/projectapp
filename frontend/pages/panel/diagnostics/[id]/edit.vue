<template>
  <div>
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
      :loading="confirmState.busy"
      @confirm="handleConfirmed"
      @secondary="handleSecondaryAction"
      @cancel="handleCancelled"
    />
    <DiagnosticActionsModal
      :visible="showActionsModal"
      :diagnostic="store.current || {}"
      @close="showActionsModal = false"
      @send="onSendInitial"
      @resend="onResend"
      @analyze="onMarkAnalysis"
      @send-final="onSendFinal"
      @delete="onDelete"
    />

    <!-- Pre-send scorecard -->
    <BaseModal v-model="scorecardOpen" kind="confirm">
      <div class="p-6" data-testid="diagnostic-scorecard-modal">
        <div class="flex items-center justify-between gap-3">
          <h3 class="text-lg font-semibold text-text-default">
            {{ scorecardTitle }}
          </h3>
          <BaseBadge v-if="scorecard" :variant="scorecard.can_send ? 'success' : 'warning'">
            {{ scorecard.score }}/10
          </BaseBadge>
        </div>

        <div v-if="scorecardLoading" class="py-6 space-y-3">
          <BaseSkeleton variant="line" class="w-2/3" />
          <BaseSkeleton variant="line" class="w-1/2" />
          <BaseSkeleton variant="line" class="w-3/5" />
        </div>

        <ul v-else-if="scorecard" class="mt-4 space-y-2">
          <li
            v-for="check in scorecard.checks"
            :key="check.key"
            class="flex items-start gap-2 text-sm"
          >
            <span
              class="mt-0.5 font-semibold"
              :class="check.passed
                ? 'text-success-strong'
                : (check.blocker ? 'text-danger-strong' : 'text-warning-strong')"
              aria-hidden="true"
            >{{ check.passed ? '✓' : '✗' }}</span>
            <span :class="check.passed ? 'text-text-muted' : 'text-text-default'">
              {{ check.label }}
              <span
                v-if="!check.passed && check.blocker"
                class="ml-1 text-2xs uppercase tracking-wide font-medium text-danger-strong"
              >bloqueante</span>
            </span>
          </li>
        </ul>

        <BaseAlert v-if="scorecard && !scorecard.can_send" variant="danger" class="mt-4">
          Completa los ítems bloqueantes antes de enviar al cliente.
        </BaseAlert>

      </div>
      <template #footer>
        <BaseModalActions>
          <BaseButton variant="ghost" size="md" @click="scorecardKind = null">Cancelar</BaseButton>
          <BaseButton
            variant="primary"
            size="md"
            :loading="scorecardSending"
            :disabled="!scorecard || !scorecard.can_send"
            data-testid="scorecard-send-btn"
            @click="confirmScorecardSend"
          >
            {{ scorecardTitle }}
          </BaseButton>
        </BaseModalActions>
      </template>
    </BaseModal>

    <div class="mb-8">
      <BaseButton as="NuxtLink" :to="localePath('/panel/diagnostics')" variant="link" size="sm">
        <BaseActionIcon action="back" />
        Volver a diagnósticos
      </BaseButton>
    </div>

    <div v-if="!isOpen && !loadError" class="py-16 text-center text-text-subtle text-sm">
      Cargando…
    </div>

    <div v-else-if="!isOpen" class="py-16 text-center text-danger-strong text-sm">
      {{ loadError }}
    </div>

    <template v-else>
      <!-- Sticky header: title + investment + status -->
      <div
        class="sticky top-0 z-30 -mx-4 px-4 py-3 mb-6 sm:-mx-6 sm:px-6 panel-desktop:-mx-8 panel-desktop:px-8
               bg-surface/80 backdrop-blur-md
               border-b border-border-muted transition-all"
      >
        <div class="flex flex-wrap items-center gap-2 sm:gap-3">
          <h1 class="text-lg sm:text-xl font-light text-text-default truncate">
            {{ store.current.title }}
          </h1>
          <span
            v-if="store.current.investment_amount > 0"
            class="text-sm sm:text-base font-light text-text-subtle whitespace-nowrap"
          >
            ({{ formatInvestment(store.current.investment_amount, store.current.currency) }})
          </span>
          <DiagnosticStatusBadge :status="store.current.status" />
          <DiagnosticExpirationChip
            :expires-at="store.current.expires_at"
            :is-expired="store.current.is_expired"
            :days-remaining="store.current.days_remaining"
          />
        </div>
      </div>

      <!-- Sobre las pestañas: lo pendiente puede estar en una que no se está
           mirando. Las secciones no cuentan acá: se autoguardan. -->
      <UnsavedChangesNotice
        v-if="hasChanges"
        class="mb-4"
        :title="unsavedTitle"
        :detail="unsavedDetail"
        message="Los datos generales y la URL personalizada se guardan cada uno con su propio botón. Si sales de esta página, lo pendiente se pierde."
        :can-save="false"
        :can-discard="false"
        testid="diagnostic-unsaved-notice"
      />

      <!-- Tabs -->
      <BaseTabs :tabs="tabs" v-model="activeTab" />

      <!-- General -->
      <section v-if="activeTab === 'general'" class="tab-panel">
        <TabSplitLayout ratio="3:2">
          <template #aside>
        <!-- Editable slug (URL personalizada) -->
        <div class="bg-surface border border-border-muted rounded-xl p-4 sm:p-5 mb-4">
          <label class="text-xs font-medium text-text-muted uppercase tracking-wider" for="diagnostic-slug-input">
            URL personalizada
          </label>
          <div class="mt-2 flex flex-wrap items-stretch gap-2">
            <div class="flex-1 min-w-[260px] flex items-stretch rounded-lg border border-input-border bg-surface-raised focus-within:border-focus-ring focus-within:ring-1 focus-within:ring-focus-ring/30">
              <span class="px-3 flex items-center text-xs text-text-subtle border-r border-input-border select-none">/diagnostic/</span>
              <input
                id="diagnostic-slug-input"
                v-model="slugDraft"
                type="text"
                data-testid="diagnostic-slug-input"
                class="flex-1 bg-transparent px-3 py-2 text-sm text-text-default placeholder:text-text-subtle focus:outline-none font-mono"
                placeholder="maria-lopez"
                maxlength="120"
                @keydown.enter.prevent="saveSlug"
              />
            </div>
            <BaseButton
              variant="primary"
              size="sm"
              :loading="slugSaving"
              :disabled="slugDraft === (store.current?.slug || '')"
              disabled-reason="Cambia la URL personalizada antes de guardarla."
              @click="saveSlug"
            >
              {{ slugSaving ? 'Guardando…' : (slugSaved ? 'Guardado' : 'Guardar') }}
            </BaseButton>
            <BaseButton
              variant="secondary"
              size="sm"
              title="Regenerar desde el nombre del cliente"
              @click="regenerateSlugFromName"
            >
              Regenerar
            </BaseButton>
          </div>
          <p v-if="slugError" class="text-xs text-danger-strong mt-2">{{ slugError }}</p>
          <p v-else class="text-xs text-text-subtle mt-2">
            Solo minúsculas, números y guiones. El cliente verá esta URL en el enlace.
          </p>
        </div>

        <!-- Read-only info grid -->
        <div class="bg-surface-raised rounded-xl p-4 sm:p-5 mb-6 grid grid-cols-1 sm:grid-cols-2 gap-4 text-sm">
          <div>
            <span class="text-text-subtle text-xs">ID</span>
            <p class="text-text-muted font-mono text-xs mt-0.5">#{{ store.current.id }}</p>
          </div>

          <div v-if="store.current.public_url">
            <div class="flex items-center gap-1">
              <span class="text-text-subtle text-xs">URL pública</span>
              <BaseActionButton
                action="copy"
                :label="publicUrlFeedback.label || 'Copiar URL pública'"
                :status-label="publicUrlFeedback.label"
                :status-tone="publicUrlFeedback.tone"
                class="text-text-subtle hover:text-text-brand transition-colors"
                @click="copyPublicUrl"
              />
            </div>
            <p class="mt-0.5">
              <a :href="store.current.public_url" target="_blank" rel="noopener noreferrer" class="text-text-brand hover:underline text-xs break-all">
                {{ store.current.public_url }}
              </a>
            </p>
          </div>

          <div>
            <span class="text-text-subtle text-xs">Vistas</span>
            <p class="text-text-muted mt-0.5">
              <span class="font-medium">{{ store.current.view_count }}</span>
              <span v-if="store.current.last_viewed_at" class="text-text-subtle text-xs ml-1">· última {{ formatDate(store.current.last_viewed_at) }}</span>
              <span v-else class="text-text-subtle text-xs ml-1">· sin vistas</span>
            </p>
          </div>
          <div>
            <span class="text-text-subtle text-xs">Creado</span>
            <p class="text-text-muted mt-0.5 text-xs">{{ formatDate(store.current.created_at) }}</p>
          </div>
          <div v-if="store.current.initial_sent_at">
            <span class="text-text-subtle text-xs">Envío inicial</span>
            <p class="text-text-muted mt-0.5 text-xs">{{ formatDate(store.current.initial_sent_at) }}</p>
          </div>
          <div v-if="store.current.final_sent_at">
            <span class="text-text-subtle text-xs">Envío final</span>
            <p class="text-text-muted mt-0.5 text-xs">{{ formatDate(store.current.final_sent_at) }}</p>
          </div>
          <div v-if="store.current.responded_at">
            <span class="text-text-subtle text-xs">Respondido</span>
            <p class="text-text-muted mt-0.5 text-xs">{{ formatDate(store.current.responded_at) }}</p>
          </div>
        </div>

          </template>

          <template #main>
        <!-- Editable form -->
        <form class="bg-surface rounded-xl shadow-sm border border-border-muted" @submit.prevent="handleUpdate">
          <div class="p-4 sm:p-8 space-y-6">
            <BaseFormField label="Título">
              <BaseInput v-model="form.title" type="text" required data-testid="diagnostic-edit-title" />
            </BaseFormField>

            <!-- Client picker (autocomplete + snapshot fields) -->
            <div class="space-y-4 border border-border-muted rounded-xl p-4 bg-surface-raised">
              <div>
                <label class="block text-sm font-medium text-text-default mb-1">Cliente</label>
                <ClientAutocomplete
                  v-model="form.client_id"
                  :initial-label="form.client_label"
                  test-id="diagnostic-edit-client-autocomplete"
                  placeholder="Buscar cliente por nombre, email o empresa…"
                  @select="onClientSelected"
                />
                <p class="text-xs text-text-subtle mt-1">
                  Busca y selecciona un cliente existente. Si no tiene email real, las automatizaciones de correo quedarán pausadas.
                </p>
              </div>

              <!-- Placeholder warning badge -->
              <div
                v-if="store.current?.client?.is_email_placeholder"
                class="flex items-start gap-2 px-3 py-2 rounded-lg bg-warning-soft"
              >
                <span class="text-warning-strong text-xs font-medium">
                  📧 Email pendiente — las automatizaciones de correo están pausadas para este cliente.
                </span>
              </div>

              <!-- Snapshot fields -->
              <BaseFormRow :cols="2" :gap="4">
                <BaseFormField label="Nombre snapshot" size="sm">
                  <BaseInput v-model="form.client_name" type="text" size="sm" data-testid="diagnostic-edit-client-name" />
                </BaseFormField>
                <BaseFormField label="Email snapshot" size="sm">
                  <BaseInput v-model="form.client_email" type="email" size="sm" data-testid="diagnostic-edit-client-email" />
                </BaseFormField>
                <BaseFormField label="Teléfono / WhatsApp" size="sm">
                  <BaseInput v-model="form.client_phone" type="tel" size="sm" placeholder="+57 300 123 4567" data-testid="diagnostic-edit-client-phone" />
                </BaseFormField>
                <BaseFormField label="Empresa" size="sm">
                  <BaseInput v-model="form.client_company" type="text" size="sm" placeholder="Acme Inc." data-testid="diagnostic-edit-client-company" />
                </BaseFormField>
              </BaseFormRow>

              <!-- Propagate-to-profile checkbox -->
              <BaseCheckbox v-model="form.propagate_client_updates" data-testid="diagnostic-edit-client-propagate">
                Actualizar el perfil del cliente con estos cambios (también se reflejarán en sus otras propuestas y diagnósticos).
              </BaseCheckbox>
            </div>

            <BaseFormField label="Idioma" for="diagnostic-edit-language" hint="Solo afecta los títulos por defecto al crear. Cambiar aquí no regenera las secciones existentes.">
              <BaseChoiceSelect
                id="diagnostic-edit-language"
                v-model="form.language"
                :options="[{ value: 'es', label: 'Español' }, { value: 'en', label: 'English' }]"
              />
            </BaseFormField>

            <BaseFormRow
              :cols="2"
              :gap="4"
              help="El pago final se calcula como 100 menos el pago inicial."
            >
              <BaseFormField label="Inversión total">
                <BaseInput
                  v-model.number="form.investment_amount"
                  type="number"
                  min="0"
                  step="0.01"
                  data-testid="diagnostic-edit-investment"
                />
              </BaseFormField>
              <BaseFormField label="Moneda" for="diagnostic-edit-currency">
                <BaseChoiceSelect
                  id="diagnostic-edit-currency"
                  v-model="form.currency"
                  :options="[{ value: 'COP', label: 'COP' }, { value: 'USD', label: 'USD' }]"
                />
              </BaseFormField>
            </BaseFormRow>

            <BaseFormRow :cols="2" :gap="4">
              <BaseFormField label="% pago inicial">
                <div class="flex items-center gap-2">
                  <BaseInput v-model.number="form.payment_initial_pct" type="number" min="0" max="100" step="1" />
                  <span class="text-sm text-text-muted">%</span>
                </div>
              </BaseFormField>
              <BaseFormField label="% pago final">
                <div class="flex items-center gap-2">
                  <BaseInput
                    v-model.number="form.payment_final_pct"
                    type="number"
                    min="0"
                    max="100"
                    step="1"
                    disabled
                    title="Se calcula automáticamente como 100 menos el porcentaje del pago inicial."
                  />
                  <span class="text-sm text-text-muted">%</span>
                </div>
              </BaseFormField>
            </BaseFormRow>

            <BaseFormField label="Duración (texto)">
              <BaseInput v-model="form.duration_label" type="text" placeholder="Ej: 1 semana" />
            </BaseFormField>

            <BaseFormField label="Vigencia de la propuesta" for="diagnostic-edit-expiry" hint="Se fija automáticamente al primer envío; puedes ajustarla.">
              <input
                id="diagnostic-edit-expiry"
                v-model="form.expires_at"
                type="datetime-local"
                class="w-full px-3 py-2 rounded-lg border border-input-border bg-input-bg text-text-default text-sm focus:outline-none focus:ring-2 focus:ring-focus-ring/40"
              />
            </BaseFormField>
          </div>

          <!-- Sticky action bar -->
          <div class="sticky bottom-0 rounded-b-xl bg-surface/95 backdrop-blur-sm border-t border-border-muted px-4 sm:px-5 py-3 shadow-[0_-4px_6px_-1px_rgba(0,0,0,0.05)] z-20">
            <div class="flex flex-wrap items-center gap-2 sm:gap-3 pr-14 sm:pr-0">
              <BaseButton
                type="submit"
                variant="primary"
                size="md"
                :loading="isSavingGeneral"
                :disabled="isSavingGeneral"
                data-testid="diagnostic-edit-submit"
              >
                {{ isSavingGeneral ? 'Guardando…' : 'Guardar cambios' }}
              </BaseButton>

              <BaseButton
                variant="secondary"
                size="md"
                data-testid="diagnostic-actions-menu"
                aria-label="Acciones del diagnóstico"
                title="Más acciones"
                class="!w-10 !h-10 !p-0"
                @click="showActionsModal = true"
              >
          <BaseActionIcon action="more" />
              </BaseButton>

              <BaseButton
                v-if="nextAction"
                type="button"
                :variant="nextAction.variant"
                size="md"
                :disabled="isSavingGeneral || scorecardLoading"
                :data-testid="'diagnostic-next-action-' + nextAction.key"
                class="ml-auto shadow-sm"
                @click="handleNextAction"
              >
                {{ nextAction.label }}
              </BaseButton>
            </div>
          </div>
        </form>
          </template>
        </TabSplitLayout>
      </section>

      <!-- Correos -->
      <div v-if="activeTab === 'emails'" class="tab-panel">
        <DiagnosticEmailsTab :diagnostic="store.current" />
      </div>

      <!-- Documentos (adjuntos) -->
      <div v-if="activeTab === 'documents'" class="tab-panel max-w-screen-2xl mx-auto">
        <DiagnosticDocumentsTab :diagnostic="store.current" />
      </div>

      <!-- Secciones (JSON-driven content) -->
      <section v-if="activeTab === 'sections'" class="tab-panel max-w-screen-2xl mx-auto">
        <div v-if="orderedSections.length" class="mb-4 bg-surface rounded-xl shadow-sm border border-border-muted px-5 py-4">
          <div class="flex items-center justify-between mb-2">
            <span class="text-xs font-semibold text-text-muted uppercase tracking-wider">Completitud de secciones</span>
            <span class="text-sm font-bold" :class="sectionCompletenessColor.text">
              {{ sectionCompleteness }}%
            </span>
          </div>
          <div class="w-full h-2 bg-surface-raised rounded-full overflow-hidden">
            <div
              class="h-full rounded-full motion-safe:transition-all motion-safe:duration-slow motion-safe:ease-out-soft"
              :class="sectionCompletenessColor.bar"
              :style="{ width: sectionCompleteness + '%' }"
            />
          </div>
          <p class="text-2xs text-text-subtle mt-1.5">
            {{ sectionsWithContent }}/{{ enabledSectionsCount }} secciones habilitadas tienen contenido.
          </p>
        </div>
        <div class="text-xs text-text-muted mb-3">
          Cada tarjeta representa una sección visible para el cliente. Los cambios se guardan
          automáticamente al perder foco.
        </div>
        <div class="space-y-3">
          <DiagnosticSectionEditor
            v-for="section in orderedSections"
            :key="section.id"
            :section="sectionWithEdits(section)"
            :is-saving="sectionSavingId === section.id"
            :last-saved-at="sectionLastSaved[section.id]"
            :save-error="sectionSaveErrors[section.id] || ''"
            :revision="sectionRevisions[section.id]"
            @update:content="(json) => onSectionContentChange(section, json)"
            @update:section="(meta) => onSectionMetaChange(section, meta)"
            @reset="() => onSectionReset(section)"
            @retry="() => retrySectionSave(section)"
          />
        </div>
      </section>

      <!-- Prompt -->
      <section v-if="activeTab === 'prompt'" class="tab-panel max-w-screen-2xl mx-auto">
        <DiagnosticPromptPanel />
      </section>

      <!-- JSON (export + import) -->
      <section v-if="activeTab === 'json'" class="tab-panel max-w-screen-2xl mx-auto">
        <!-- Summary metrics -->
        <div class="grid grid-cols-2 md:grid-cols-4 gap-3 mb-6">
          <div class="bg-surface rounded-xl shadow-sm border border-border-muted p-4">
            <p class="text-xs font-medium text-text-subtle uppercase tracking-wide">Secciones</p>
            <p class="mt-1.5 text-2xl font-light text-text-default tabular-nums">{{ jsonSummary.total }}</p>
            <p class="text-xs text-text-muted mt-0.5">
              {{ jsonSummary.enabled }} habilitadas · {{ jsonSummary.enabledPct }}%
            </p>
          </div>
          <div class="bg-surface rounded-xl shadow-sm border border-border-muted p-4">
            <p class="text-xs font-medium text-text-subtle uppercase tracking-wide">Progreso</p>
            <p class="mt-1.5 text-2xl font-light text-text-default tabular-nums">{{ jsonSummary.progressPct }}%</p>
            <div class="mt-2 h-1.5 rounded-full bg-surface-raised overflow-hidden">
              <div
                class="h-full bg-primary transition-all"
                :style="{ width: `${jsonSummary.progressPct}%` }"
              />
            </div>
            <p class="text-xs text-text-muted mt-1.5">
              {{ jsonSummary.completed }}/{{ jsonSummary.enabled }} con contenido
            </p>
          </div>
          <div class="bg-surface rounded-xl shadow-sm border border-border-muted p-4">
            <p class="text-xs font-medium text-text-subtle uppercase tracking-wide">Tamaño JSON</p>
            <p class="mt-1.5 text-2xl font-light text-text-default tabular-nums">{{ jsonSummary.sizeLabel }}</p>
            <p class="text-xs text-text-muted mt-0.5">Metadata + secciones</p>
          </div>
          <div class="bg-surface rounded-xl shadow-sm border border-border-muted p-4">
            <p class="text-xs font-medium text-text-subtle uppercase tracking-wide">Última actualización</p>
            <p
              class="mt-1.5 text-sm font-medium text-text-default"
              :title="jsonSummary.updatedAt || ''"
            >
              <span v-if="jsonSummary.updatedAt">{{ formatDate(jsonSummary.updatedAt) }}</span>
              <span v-else class="text-text-subtle">—</span>
            </p>
            <p class="text-xs text-text-muted mt-0.5">Al guardar cambios</p>
          </div>
        </div>

        <TabSplitLayout>
          <template #main>
        <!-- Current JSON (read-only) -->
        <div class="bg-surface rounded-xl shadow-sm border border-border-muted p-4 sm:p-6">
          <div class="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3 mb-4">
            <div>
              <h3 class="text-sm font-medium text-text-default">JSON del diagnóstico</h3>
              <p class="text-xs text-text-subtle mt-0.5">Representación JSON completa — se actualiza al guardar cambios en otras pestañas.</p>
            </div>
            <div class="flex items-center gap-2 flex-shrink-0">
              <BaseButton variant="secondary" size="sm" data-testid="diagnostic-json-refresh" @click="refreshExportJson">
                <BaseActionIcon action="refresh" />
                Actualizar
              </BaseButton>
              <BaseButton variant="secondary" size="sm" @click="copyExportJson">
                <BaseActionIcon action="copy" />
                {{ jsonCopied ? '¡Copiado!' : 'Copiar' }}
              </BaseButton>
              <BaseButton variant="secondary" size="sm" @click="downloadExportJson">
                <BaseActionIcon action="download" />
                Descargar
              </BaseButton>
            </div>
          </div>
          <textarea
            :value="exportJsonString"
            readonly
            rows="18"
            class="bg-input-bg w-full px-4 py-3 border border-border-default rounded-xl text-xs font-mono leading-relaxed
                   text-text-default outline-none resize-y cursor-text select-all"
          />
        </div>

          </template>

          <template #aside>
        <!-- Import JSON -->
        <div class="bg-surface rounded-xl shadow-sm border border-border-muted p-4 sm:p-6">
          <h3 class="text-sm font-medium text-text-default mb-1">Importar JSON</h3>
          <p class="text-xs text-text-subtle mb-4">Pega o sube un JSON para reemplazar el contenido del diagnóstico (metadata + secciones).</p>

          <div class="flex items-center gap-3 mb-3">
            <label
              class="inline-flex items-center gap-2 px-3 py-1.5 border border-border-default rounded-lg text-xs
                     text-text-default hover:bg-surface-raised cursor-pointer transition-colors"
            >
                  <BaseActionIcon action="upload" />
              Subir .json
              <input type="file" accept=".json" class="hidden" @change="handleJsonFileUpload" />
            </label>
            <span v-if="jsonImportFileName" class="text-xs text-text-muted">{{ jsonImportFileName }}</span>
          </div>

          <textarea
            v-model="jsonImportRaw"
            rows="10"
            placeholder="Pega aquí el JSON completo del diagnóstico..."
            class="bg-input-bg w-full px-4 py-3 border border-border-default text-input-text placeholder:text-input-placeholder rounded-xl text-xs font-mono leading-relaxed
                   focus:ring-2 focus:ring-focus-ring/30 focus:border-focus-ring outline-none resize-y"
            @input="parseImportJson"
          />

          <div v-if="jsonImportError" class="mt-2 text-sm bg-danger-soft text-danger-strong px-4 py-2 rounded-lg">
            {{ jsonImportError }}
          </div>

          <div v-if="jsonImportParsed && !jsonImportError" class="mt-3 bg-primary-soft rounded-lg px-4 py-3">
            <div class="flex flex-wrap gap-x-6 gap-y-1 text-sm">
              <span><span class="text-text-muted">Cliente:</span> <span class="font-medium text-text-default">{{ jsonImportPreview.clientName }}</span></span>
              <span><span class="text-text-muted">Secciones:</span> <span class="font-medium text-text-default">{{ jsonImportPreview.sectionCount }}</span></span>
              <span v-if="jsonImportPreview.investment"><span class="text-text-muted">Inversión:</span> <span class="font-medium text-text-default">{{ jsonImportPreview.investment }}</span></span>
            </div>
          </div>

          <div v-if="jsonImportParsed && !jsonImportError" class="mt-4 flex flex-wrap items-center gap-3">
            <BaseButton
              variant="primary"
              size="md"
              :loading="isApplyingJson"
              :disabled="isApplyingJson"
              @click="handleApplyImportJson"
            >
              {{ isApplyingJson ? 'Aplicando…' : 'Aplicar JSON' }}
            </BaseButton>
            <p class="text-xs text-text-subtle">Esto reemplazará la metadata y todas las secciones del diagnóstico.</p>
          </div>

          <div v-if="jsonImportMsg" class="mt-3 text-sm px-4 py-3 rounded-xl" :class="jsonImportMsg.type === 'success' ? 'bg-success-soft text-success-strong' : 'bg-danger-soft text-danger-strong'">
            {{ jsonImportMsg.text }}
          </div>
        </div>
          </template>
        </TabSplitLayout>
      </section>

      <!-- Actividad -->
      <div v-if="activeTab === 'activity'" class="tab-panel max-w-screen-2xl mx-auto">
        <DiagnosticActivityTab
          :diagnostic="store.current"
          @log="onLogActivity"
        />
      </div>

      <!-- Analytics -->
      <div v-if="activeTab === 'analytics'" class="tab-panel max-w-screen-2xl mx-auto">
        <DiagnosticAnalytics
          :diagnostic-id="id"
          :diagnostic="store.current"
          :loader="() => store.fetchAnalytics(id)"
        />
      </div>
    </template>
  </div>
</template>

<script setup>
import { withoutEditorialPrefix } from '~/utils/editorialMetadata';
import { ref, reactive, computed, watch, onMounted, onBeforeUnmount, onUnmounted } from 'vue';
import { useDiagnosticsStore } from '~/stores/diagnostics';
import { DIAGNOSTIC_STATUS, DIAGNOSTIC_ANALYTICS_THRESHOLDS } from '~/stores/diagnostics_constants';
import DiagnosticStatusBadge from '~/components/WebAppDiagnostic/DiagnosticStatusBadge.vue';
import DiagnosticExpirationChip from '~/components/WebAppDiagnostic/DiagnosticExpirationChip.vue';
import DiagnosticSectionEditor from '~/components/WebAppDiagnostic/admin/DiagnosticSectionEditor.vue';
import DiagnosticPromptPanel from '~/components/WebAppDiagnostic/admin/DiagnosticPromptPanel.vue';
import DiagnosticActivityTab from '~/components/WebAppDiagnostic/admin/DiagnosticActivityTab.vue';
import DiagnosticAnalytics from '~/components/WebAppDiagnostic/admin/DiagnosticAnalytics.vue';
import DiagnosticEmailsTab from '~/components/WebAppDiagnostic/DiagnosticEmailsTab.vue';
import DiagnosticDocumentsTab from '~/components/WebAppDiagnostic/DiagnosticDocumentsTab.vue';
import DiagnosticActionsModal from '~/components/WebAppDiagnostic/DiagnosticActionsModal.vue';
import ConfirmModal from '~/components/ConfirmModal.vue';
import ClientAutocomplete from '~/components/ui/ClientAutocomplete.vue';
import TabSplitLayout from '~/components/panel/TabSplitLayout.vue';
import { useConfirmModal } from '~/composables/useConfirmModal';
import { useUnsavedGuard } from '~/composables/useUnsavedGuard';
import UnsavedChangesNotice from '~/components/panel/UnsavedChangesNotice.vue';
import { usePanelNotify } from '~/composables/usePanelNotify';
import { useClientLinkNotice } from '~/composables/useClientLinkNotice';
import { useClipboardFeedback } from '~/composables/useClipboardFeedback';
import { usePanelRefresh } from '~/composables/usePanelRefresh';
import { clientContactFields } from '~/utils/clientContact';
import { isLinkShared } from '~/utils/clientLink';
import { getDiagnosticNextAction } from '~/utils/diagnosticNextAction';
import { randomLinkLetters, toLinkWithLetters } from '~/utils/slugify';
import { formatDateTime } from '~/utils/formatDate';
import { toLocalDatetime } from '~/utils/proposalExpiry';

definePageMeta({ layout: 'admin', middleware: ['admin-auth'] });

const route = useRoute();
const router = useRouter();
const localePath = useLocalePath();
const store = useDiagnosticsStore();
const {
  confirmState, requestConfirm, handleConfirmed, handleSecondaryAction, handleCancelled,
} = useConfirmModal();
const notify = usePanelNotify();
useClientLinkNotice(() => store.current);
const clipboardFeedback = useClipboardFeedback();
const publicUrlFeedback = computed(() => clipboardFeedback.feedbackFor('public-url'));

const moneyFormatter = new Intl.NumberFormat('es-CO', { maximumFractionDigits: 0 });

function formatMoney(amount) {
  const n = Number(amount);
  if (Number.isNaN(n)) return amount;
  return moneyFormatter.format(n);
}
function formatInvestment(value, currency = 'COP') {
  if (!value) return '';
  const num = Number(value);
  return '$' + num.toLocaleString('es-CO', { minimumFractionDigits: 0, maximumFractionDigits: 0 }) + ' ' + currency;
}
function formatDate(iso) {
  return formatDateTime(iso, { fallback: '' });
}

const id = computed(() => Number(route.params.id));
// The store keeps the last diagnostic that was open: it may be another one, or this one as it was on the last visit.
// Under this address, only its own can be seen and saved, once it was read on this visit.
const loaded = ref(false);
const loadError = ref('');
const isOpen = computed(() => loaded.value && store.current?.id === id.value);
let pageLeft = false;
const status = computed(() => store.current?.status);

const hasEmailsTab = computed(() =>
  [DIAGNOSTIC_STATUS.SENT, DIAGNOSTIC_STATUS.VIEWED, DIAGNOSTIC_STATUS.NEGOTIATING,
   DIAGNOSTIC_STATUS.ACCEPTED, DIAGNOSTIC_STATUS.REJECTED, DIAGNOSTIC_STATUS.FINISHED]
    .includes(status.value),
);
const hasDocumentsTab = computed(() =>
  [DIAGNOSTIC_STATUS.NEGOTIATING, DIAGNOSTIC_STATUS.ACCEPTED,
   DIAGNOSTIC_STATUS.REJECTED, DIAGNOSTIC_STATUS.FINISHED]
    .includes(status.value),
);

const tabs = computed(() => {
  const base = [{ id: 'general', label: 'General' }];
  if (hasEmailsTab.value)    base.push({ id: 'emails',    label: 'Correos' });
  if (hasDocumentsTab.value) base.push({ id: 'documents', label: 'Documentos' });
  base.push(
    { id: 'sections',  label: 'Secciones' },
    { id: 'prompt',    label: 'Prompt diagnóstico' },
    { id: 'json',      label: 'JSON' },
    { id: 'activity',  label: 'Actividad' },
    { id: 'analytics', label: 'Analytics' },
  );
  return base;
});
const tabIds = computed(() => tabs.value.map((t) => t.id));

const LEGACY_TAB_REDIRECTS = { pricing: 'general', radiography: 'sections', technical: 'sections', plantillas: 'json', summary: 'general' };
const initialQueryTab = route.query.tab;

// Apply legacy redirects eagerly; accept any string for now so a bookmarked tab
// like `?tab=emails` is not prematurely dropped while `store.current` is still loading.
const activeTab = ref(LEGACY_TAB_REDIRECTS[initialQueryTab] || initialQueryTab || 'general');

watch(activeTab, (tab) => {
  // `general` es el aterrizaje por defecto y no se escribe.
  const query = { ...route.query };
  if (tab === 'general') delete query.tab;
  else query.tab = tab;
  if (query.tab === route.query.tab) return;
  router.replace({ query });
});

// Once the diagnostic is loaded, drop the active tab back to General if it isn't allowed
// for the current status (fixes the ?tab=emails-on-draft case too).
watch([tabIds, () => store.current], ([ids, current]) => {
  if (current && !ids.includes(activeTab.value)) {
    activeTab.value = 'general';
  }
});

// Honor legacy tab ids if the route changes during the session (link clicks, browser back).
watch(() => route.query.tab, (raw) => {
  if (raw && LEGACY_TAB_REDIRECTS[raw] && activeTab.value !== LEGACY_TAB_REDIRECTS[raw]) {
    activeTab.value = LEGACY_TAB_REDIRECTS[raw];
  }
});

const slugDraft = ref('');
const slugError = ref('');
const slugSaving = ref(false);
const slugSaved = ref(false);
let slugSavedTimer = null;
const slugRegex = /^[a-z0-9]+(?:-[a-z0-9]+)*$/;
let regeneratedSlug = null;

watch(
  () => store.current?.slug,
  (value, previous) => {
    // Saving another client can make the link again: an address typed and not saved yet stays.
    // The one that «Regenerar» wrote does not: it names the client the diagnostic had.
    if ([previous || '', regeneratedSlug].includes(slugDraft.value)) slugDraft.value = value || '';
  },
  { immediate: true },
);

async function regenerateSlugFromName() {
  if (isLinkShared(store.current)) {
    const confirmed = await requestConfirm({
      title: 'Regenerar URL personalizada',
      message: 'Este diagnóstico ya se envió. Si cambias la dirección, el enlace que tiene el cliente deja de abrir.',
      variant: 'warning',
      confirmText: 'Regenerar',
      cancelText: 'Cancelar',
    });
    if (!confirmed) return;
  }
  regeneratedSlug = toLinkWithLetters(store.current?.client_name, randomLinkLetters(), { fallback: 'diagnostico' });
  slugDraft.value = regeneratedSlug;
  slugError.value = '';
}

async function saveSlug() {
  const value = (slugDraft.value || '').trim();
  slugError.value = '';
  slugSaved.value = false;
  if (value === (store.current?.slug || '')) return;
  if (value && !slugRegex.test(value)) {
    slugError.value = 'Solo minúsculas, números y guiones (sin espacios ni acentos).';
    return;
  }
  if (value.length > 120) {
    slugError.value = 'La URL personalizada no puede superar 120 caracteres.';
    return;
  }
  slugSaving.value = true;
  try {
    const result = await store.update(id.value, { slug: value });
    if (result?.success) {
      slugDraft.value = store.current?.slug || value;
      slugSaved.value = true;
      if (slugSavedTimer) clearTimeout(slugSavedTimer);
      slugSavedTimer = setTimeout(() => { slugSaved.value = false; }, 2000);
    } else {
      const errors = result?.errors || {};
      slugError.value = errors.slug?.[0] || result?.error || 'No se pudo guardar la URL.';
    }
  } finally {
    slugSaving.value = false;
  }
}

// ── Public URL copy ───────────────────────────────────────────────────
async function copyPublicUrl() {
  if (!store.current?.public_url) return;
  await clipboardFeedback.copyText({
    key: 'public-url',
    text: store.current.public_url,
    successLabel: 'Copiado: URL pública',
    errorLabel: 'No se pudo copiar la URL',
    onError: () => notify.error({
      title: 'No se pudo copiar la URL pública',
      detail: 'Tu navegador bloqueó el acceso al portapapeles.',
    }),
  });
}

// ── General editable form (title/client/language/pricing/size) ────────
const form = reactive({
  title: '',
  client_id: null,
  client_label: '',
  client_name: '',
  client_email: '',
  client_phone: '',
  client_company: '',
  propagate_client_updates: false,
  language: 'es',
  investment_amount: '',
  currency: 'COP',
  payment_initial_pct: null,
  payment_final_pct: null,
  duration_label: '',
  expires_at: '',
});

const showActionsModal = ref(false);

/** What is saved for this diagnostic, which can differ from the client's record. */
function savedClientFields() {
  const c = store.current;
  return {
    client_id: c.client?.id || null,
    client_label: c.client?.name || '',
    client_name: c.client_name || c.client?.name || '',
    client_email: c.client_email || (c.client?.is_email_placeholder ? '' : c.client?.email) || '',
    client_phone: c.client_phone || '',
    client_company: c.client_company || c.client?.company || '',
  };
}

function onClientSelected(client) {
  if (client && client.id === store.current?.client?.id) {
    Object.assign(form, savedClientFields());
    return;
  }
  Object.assign(form, clientContactFields(client), {
    client_id: client?.id ?? null,
    client_label: client?.name || '',
  });
}

function pctOrNull(v) {
  if (v === null || v === undefined || v === '') return null;
  const n = Number(v);
  return Number.isFinite(n) ? n : null;
}

watch(() => form.payment_initial_pct, (v) => {
  const n = pctOrNull(v);
  if (n === null) {
    form.payment_final_pct = null;
    return;
  }
  const clamped = Math.max(0, Math.min(100, n));
  form.payment_final_pct = 100 - clamped;
});

function syncFormGeneral() {
  if (!store.current) return;
  const c = store.current;
  const pt = c.payment_terms || {};
  form.title = c.title || '';
  Object.assign(form, savedClientFields());
  form.propagate_client_updates = false;
  form.language = c.language || 'es';
  form.investment_amount = c.investment_amount ?? '';
  form.currency = c.currency || 'COP';
  form.payment_initial_pct = pt.initial_pct ?? null;
  form.payment_final_pct = pt.final_pct ?? null;
  form.duration_label = c.duration_label || '';
  form.expires_at = toLocalDatetime(c.expires_at);
  // El watcher del slug se declara ANTES que éste, así que para cuando corre
  // esto `slugDraft` ya refleja lo guardado y la baseline sale consistente.
  // Después se fija sólo lo general: una URL a medio escribir sigue sin guardar.
  commitBaseline(Object.keys(form));
}

const isSavingGeneral = ref(false);

/**
 * Dos superficies con botón propio: los datos generales y la URL personalizada.
 * Las secciones NO entran — se autoguardan (scheduleSectionUpdate, 600 ms), y
 * avisar de algo que ya está en el servidor sería mentir.
 *
 * El slug entra como "null cuando está limpio" en vez de como su valor. Así
 * guardarlo vuelve a dejarlo en null por sí solo, sin re-fijar la baseline
 * completa —que se llevaría por delante ediciones pendientes de los datos
 * generales, porque el baseline es uno solo para toda la página—.
 */
const {
  hasChanges,
  unsavedTitle,
  unsavedDetail,
  commit: commitBaseline,
  isFieldDirty,
  guardedReload,
  guardedExport,
} = useUnsavedGuard({
  snapshot: () => ({
    ...form,
    slug: slugDraft.value === (store.current?.slug || '') ? null : slugDraft.value,
  }),
  labels: {
    title: 'título',
    client_id: 'cliente',
    client_label: 'cliente',
    client_name: 'nombre del cliente',
    client_email: 'email del cliente',
    client_phone: 'teléfono del cliente',
    client_company: 'empresa del cliente',
    propagate_client_updates: 'propagar datos al cliente',
    language: 'idioma',
    investment_amount: 'inversión',
    currency: 'moneda',
    payment_initial_pct: 'pago inicial',
    payment_final_pct: 'pago final',
    duration_label: 'duración',
    expires_at: 'fecha de expiración',
    slug: 'URL personalizada',
  },
  // Sin `save`: los datos generales y el slug se guardan por separado, cada uno
  // con su botón. Un "Guardar y salir" tendría que decidir cuál, o los dos y
  // contar una historia de fallo parcial.
  reload: loadDiagnostic,
  // La página ya monta su propio <ConfirmModal>: se inyecta ese requestConfirm
  // en vez de crear un segundo confirmState que nadie renderizaría.
  confirm: requestConfirm,
});

async function handleUpdate() {
  if (store.current?.client?.id && !form.client_id) {
    // The server would keep the linked client and save these data under it.
    notify.error({ title: 'Elige un cliente antes de guardar.', detail: 'Búscalo en la lista.' });
    return;
  }
  const payload = {
    title: form.title,
    language: form.language,
    investment_amount: form.investment_amount === '' ? null : form.investment_amount,
    currency: form.currency,
    payment_terms: {
      initial_pct: pctOrNull(form.payment_initial_pct),
      final_pct: pctOrNull(form.payment_final_pct),
    },
    duration_label: form.duration_label,
    client_name: form.client_name,
    client_email: form.client_email,
    client_phone: form.client_phone,
    client_company: form.client_company,
    propagate_client_updates: form.propagate_client_updates,
  };
  if (isFieldDirty('expires_at')) {
    payload.expires_at = form.expires_at ? new Date(form.expires_at).toISOString() : null;
  }
  if (form.client_id && form.client_id !== store.current?.client?.id) {
    payload.client_id = form.client_id;
  }
  // Se puede seguir escribiendo mientras el servidor contesta.
  const sent = { ...form };
  isSavingGeneral.value = true;
  try {
    const result = await store.update(id.value, payload);
    notifyResult(result, 'Diagnóstico actualizado.', 'Error al actualizar.');
    // syncFormGeneral no vuelve a correr acá (su watcher va por id), así que la
    // baseline se re-fija a mano. Sólo en éxito: un guardado fallido deja el
    // aviso puesto.
    if (result?.success) {
      // Lo escrito mientras tanto se compara con lo que se mandó, no con lo de
      // antes: un dato devuelto a su valor anterior también está sin guardar.
      const typed = Object.fromEntries(Object.entries(form).filter(([key, value]) => value !== sent[key]));
      const sameClient = form.client_id === sent.client_id;
      Object.assign(form, sent);
      // Con otro cliente, el servidor completa los datos con los de su ficha:
      // se muestra lo que quedó guardado, que puede no ser lo que se mandó.
      if (payload.client_id && sameClient) Object.assign(form, savedClientFields());
      commitBaseline(Object.keys(form));
      Object.assign(form, typed);
    }
  } finally {
    isSavingGeneral.value = false;
  }
}

/** `about` names the diagnostic when the answer takes long, because another one may be on screen by then. */
function notifyResult(result, successTitle, failTitle, about = '') {
  if (result?.success) {
    notify.success({ title: successTitle, detail: about });
  } else {
    notify.error({ title: result?.message || failTitle, detail: [about, result?.hint].filter(Boolean).join(': ') });
  }
}

watch(() => store.current?.id, syncFormGeneral, { immediate: true });

// ── Next action (sticky bar) ──────────────────────────────────────────
const nextAction = computed(() => getDiagnosticNextAction(store.current));

function handleNextAction() {
  const a = nextAction.value;
  if (!a) return;
  if (a.key === 'send') return onSendInitial();
  if (a.key === 'analyze') return onMarkAnalysis();
  if (a.key === 'send-final') return onSendFinal();
}

// ── Sections tab ──────────────────────────────────────────────────────
const orderedSections = computed(() => {
  const list = store.current?.sections || [];
  return [...list].sort((a, b) => a.order - b.order);
});

function sectionHasContent(section) {
  const content = section?.content_json;
  if (!content || typeof content !== 'object') return false;
  const hasValue = (v) => {
    if (v == null) return false;
    if (typeof v === 'string') return v.trim().length > 0;
    if (typeof v === 'number') return v !== 0;
    if (Array.isArray(v)) return v.some(hasValue);
    if (typeof v === 'object') return Object.values(v).some(hasValue);
    return Boolean(v);
  };
  for (const [key, value] of Object.entries(content)) {
    if (key === 'index' || key === 'title') continue;
    if (hasValue(value)) return true;
  }
  return false;
}

const enabledSectionsCount = computed(
  () => orderedSections.value.filter((s) => s.is_enabled).length,
);
const sectionsWithContent = computed(
  () => orderedSections.value.filter((s) => s.is_enabled && sectionHasContent(s)).length,
);
const sectionCompleteness = computed(() =>
  enabledSectionsCount.value
    ? Math.round((sectionsWithContent.value / enabledSectionsCount.value) * 100)
    : 0,
);
const sectionCompletenessColor = computed(() => {
  const pct = sectionCompleteness.value;
  const { GOOD, WARN } = DIAGNOSTIC_ANALYTICS_THRESHOLDS.COVERAGE;
  if (pct >= GOOD) return { text: 'text-text-brand', bar: 'bg-primary' };
  if (pct >= WARN) return { text: 'text-warning-strong', bar: 'bg-warning-strong' };
  return { text: 'text-danger-strong', bar: 'bg-danger-strong' };
});

const sectionSavingId = ref(null);
const sectionLastSaved = reactive({});
const sectionTimers = new Map();

const sectionSaveErrors = reactive({});
// What was edited and the server does not have yet.
const sectionPendingPayload = new Map();
// What the current request of each section carries. There is one at a time, so
// an older answer never lands on a newer one.
const sectionSentPayload = new Map();
// Grows to make a section's editor take the stored content again.
const sectionRevisions = reactive({});

/** The section as its editor has to open it: coming back to the tab keeps the last edits. */
function sectionWithEdits(section) {
  const edits = sectionPendingPayload.get(section.id);
  return edits ? { ...section, ...edits } : section;
}

function repaintSection(sectionId) {
  sectionRevisions[sectionId] = (sectionRevisions[sectionId] || 0) + 1;
}

/**
 * Bring the diagnostic from the server and show it in the sections too. Coming
 * back to the page opens them with the content of the last visit, and an edit
 * on top of it would overwrite whatever changed since.
 */
async function loadDiagnostic() {
  // Refreshing over changes asks first, and says that they are replaced. What is written while it answers stays.
  const replaced = hasChanges.value;
  loadError.value = '';
  const result = await store.fetchDetail(id.value);
  if (!result.success) {
    if (!isOpen.value) loadError.value = result.status === 404 ? 'No se encontró el diagnóstico.' : result.message;
    // The notices belong to the whole panel: after leaving, this one would speak over the next page.
    else if (!pageLeft) notify.error({ title: 'No se pudo volver a leer el diagnóstico', detail: 'La pantalla no cambió.' });
    return;
  }
  loaded.value = true;
  if (replaced || !hasChanges.value) {
    // Its watcher only runs when the stored one changes, and a refresh usually brings the same.
    slugDraft.value = store.current?.slug || '';
    syncFormGeneral();
  }
  result.data.sections?.forEach((section) => repaintSection(section.id));
}

/** Take away the edits waiting to be saved, because other content replaces them. */
function takeSectionEdits(sectionId) {
  const edits = sectionPendingPayload.get(sectionId);
  clearTimeout(sectionTimers.get(sectionId));
  sectionTimers.delete(sectionId);
  sectionPendingPayload.delete(sectionId);
  delete sectionSaveErrors[sectionId];
  return edits;
}

function scheduleSectionUpdate(sectionId, payload, delay = 600) {
  // Merge with any in-flight payload so a quick meta change does not drop
  // a pending content change (both share the same debounce slot).
  sectionPendingPayload.set(sectionId, {
    ...(sectionPendingPayload.get(sectionId) || {}),
    ...payload,
  });
  const existing = sectionTimers.get(sectionId);
  if (existing) clearTimeout(existing);
  sectionTimers.set(sectionId, setTimeout(async () => {
    sectionTimers.delete(sectionId);
    if (sectionSentPayload.has(sectionId)) {
      scheduleSectionUpdate(sectionId, {}, 300);
      return;
    }
    sectionSavingId.value = sectionId;
    const merged = sectionPendingPayload.get(sectionId);
    sectionSentPayload.set(sectionId, merged);
    try {
      const res = await store.updateSection(id.value, sectionId, merged);
      if (res.success) {
        sectionLastSaved[sectionId] = new Date().toLocaleTimeString('es-CO', { hour: '2-digit', minute: '2-digit' });
        delete sectionSaveErrors[sectionId];
        // Anything typed after this was sent is still waiting for its own save.
        if (sectionPendingPayload.get(sectionId) === merged) sectionPendingPayload.delete(sectionId);
      } else {
        sectionSaveErrors[sectionId] = res.message || 'Error al guardar la sección.';
      }
    } finally {
      sectionSentPayload.delete(sectionId);
      sectionSavingId.value = null;
    }
  }, delay));
}

function retrySectionSave(section) {
  if (sectionPendingPayload.has(section.id)) {
    scheduleSectionUpdate(section.id, {}, 0);
  }
}

function onSectionContentChange(section, contentJson) {
  scheduleSectionUpdate(section.id, {
    content_json: contentJson,
    ...(section.text_formats ? { text_formats: withoutEditorialPrefix(section.text_formats, '/content_json') } : {}),
  });
}
function onSectionMetaChange(section, meta) {
  scheduleSectionUpdate(section.id, meta, 300);
}
async function onSectionReset(section) {
  requestConfirm({
    title: 'Restaurar sección',
    message: `¿Restaurar «${section.title}» al contenido por defecto? Se perderán las ediciones actuales.`,
    variant: 'warning',
    confirmText: 'Restaurar',
    onConfirm: async () => {
      const edits = takeSectionEdits(section.id);
      const r = await store.resetSection(id.value, section.id);
      if (r.success) repaintSection(section.id);
      else if (edits) scheduleSectionUpdate(section.id, edits);
      notifyResult(r, 'Sección restaurada.', 'No se pudo restaurar la sección.');
    },
  });
}

onBeforeUnmount(() => {
  sectionTimers.forEach((t) => clearTimeout(t));
  sectionTimers.clear();
  // Leaving the page saves the edits that were waiting, instead of dropping them.
  sectionPendingPayload.forEach((edits, sectionId) => {
    if (store.current && edits !== sectionSentPayload.get(sectionId)) {
      store.updateSection(id.value, sectionId, edits);
    }
  });
});

// ── JSON tab (export + import) ────────────────────────────────────────
const METADATA_KEYS = [
  'title', 'language', 'investment_amount', 'currency', 'payment_terms',
  'duration_label', 'size_category', 'radiography',
];

function buildDiagnosticExport() {
  const d = store.current;
  if (!d) return null;
  const metadata = {};
  for (const k of METADATA_KEYS) {
    if (d[k] !== undefined) metadata[k] = d[k];
  }
  if (d.client) {
    metadata.client = {
      id: d.client.id,
      name: d.client.name,
      email: d.client.email,
      company: d.client.company,
    };
  }
  const sections = [...(d.sections || [])]
    .sort((a, b) => a.order - b.order)
    .map((s) => ({
      id: s.id,
      section_type: s.section_type,
      title: s.title,
      order: s.order,
      is_enabled: s.is_enabled,
      visibility: s.visibility,
      content_json: s.content_json,
      ...(s.text_formats && Object.keys(s.text_formats).length ? { text_formats: s.text_formats } : {}),
    }));
  return { metadata, sections };
}

// Lazy: only evaluated when the JSON tab is rendered (and by copy/download handlers).
const exportJsonString = computed(() => {
  const payload = buildDiagnosticExport();
  return payload ? JSON.stringify(payload, null, 2) : '';
});

const jsonSummary = computed(() => {
  const sections = store.current?.sections || [];
  const total = sections.length;
  const enabled = sections.filter((s) => s.is_enabled).length;
  const completed = sections.filter((s) => s.is_enabled && sectionHasContent(s)).length;
  const enabledPct = total ? Math.round((enabled / total) * 100) : 0;
  const progressPct = enabled ? Math.round((completed / enabled) * 100) : 0;
  const bytes = new TextEncoder().encode(exportJsonString.value).length;
  const sizeKb = bytes / 1024;
  const sizeLabel = sizeKb >= 10
    ? `${sizeKb.toFixed(0)} KB`
    : `${sizeKb.toFixed(1)} KB`;
  return {
    total,
    enabled,
    enabledPct,
    completed,
    progressPct,
    sizeLabel,
    updatedAt: store.current?.updated_at || null,
  };
});

const jsonCopied = ref(false);
let jsonCopiedTimer = null;

async function refreshExportJson() {
  // Pull a fresh copy from the server; store mutation re-renders the computed.
  // It replaces the General tab too, so it asks first when something there is not saved.
  await guardedReload();
}

async function copyExportJson() {
  try {
    await navigator.clipboard.writeText(exportJsonString.value);
    jsonCopied.value = true;
    if (jsonCopiedTimer) clearTimeout(jsonCopiedTimer);
    jsonCopiedTimer = setTimeout(() => { jsonCopied.value = false; }, 1500);
  } catch (_) { /* ignore */ }
}

function downloadExportJson() {
  const text = exportJsonString.value;
  if (!text) return;
  const slug = (store.current?.title || `diagnostic-${id.value}`)
    .toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, '') || 'diagnostic';
  const blob = new Blob([text], { type: 'application/json' });
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url;
  a.download = `${slug}.json`;
  document.body.appendChild(a);
  a.click();
  document.body.removeChild(a);
  URL.revokeObjectURL(url);
}

const jsonImportRaw = ref('');
const jsonImportParsed = ref(null);
const jsonImportError = ref('');
const jsonImportFileName = ref('');
const jsonImportMsg = ref(null);

const jsonImportPreview = computed(() => {
  const p = jsonImportParsed.value;
  if (!p) return {};
  const meta = p.metadata || {};
  const client = meta.client || {};
  const amount = meta.investment_amount;
  const currency = meta.currency || '';
  return {
    clientName: client.name || '—',
    sectionCount: Array.isArray(p.sections) ? p.sections.length : 0,
    investment: amount ? `${formatMoney(amount)} ${currency}`.trim() : '',
  };
});

function parseImportJson() {
  jsonImportMsg.value = null;
  const raw = jsonImportRaw.value.trim();
  if (!raw) {
    jsonImportParsed.value = null;
    jsonImportError.value = '';
    return;
  }
  try {
    const parsed = JSON.parse(raw);
    if (!parsed || typeof parsed !== 'object' || Array.isArray(parsed)) {
      throw new Error('El JSON raíz debe ser un objeto con `metadata` y `sections`.');
    }
    if (!Array.isArray(parsed.sections)) {
      throw new Error('`sections` debe ser un array.');
    }
    // Checked before anything is sent: the general data is saved first, on its own request.
    const own = new Set((store.current?.sections || []).map((s) => String(s.id)));
    const foreign = parsed.sections.filter((s) => !own.has(String(s?.id)));
    if (foreign.length) {
      const names = foreign.map((s) => s?.title || s?.section_type || 'sin título').join(', ');
      throw new Error(`estas secciones no son de este diagnóstico: ${names}. Usa como base el JSON de esta pestaña.`);
    }
    jsonImportParsed.value = parsed;
    jsonImportError.value = '';
  } catch (err) {
    jsonImportParsed.value = null;
    jsonImportError.value = `JSON inválido: ${err.message}`;
  }
}

function handleJsonFileUpload(event) {
  const file = event.target.files?.[0];
  if (!file) return;
  jsonImportFileName.value = file.name;
  const reader = new FileReader();
  reader.onload = (e) => {
    jsonImportRaw.value = String(e.target?.result || '');
    parseImportJson();
  };
  reader.readAsText(file);
  event.target.value = '';
}

const isApplyingJson = ref(false);

async function handleApplyImportJson() {
  if (!jsonImportParsed.value || isApplyingJson.value) return;
  jsonImportMsg.value = null;
  isApplyingJson.value = true;
  try {
    await _applyImportJson();
  } finally {
    isApplyingJson.value = false;
  }
}

/**
 * Fill General with what is stored now. What was typed there stays, still as not saved; the
 * contact data, only with the client they were typed for.
 */
function refillGeneral() {
  const before = { ...form };
  const typed = Object.keys(before).filter((key) => isFieldDirty(key));
  const ofClient = ['propagate_client_updates', ...Object.keys(savedClientFields())];
  syncFormGeneral();
  let kept = typed;
  if (typed.includes('client_id')) kept = [...typed, ...ofClient];
  else if (form.client_id !== before.client_id) kept = typed.filter((key) => !ofClient.includes(key));
  kept.forEach((key) => { form[key] = before[key]; });
}

async function _applyImportJson() {
  const { metadata = {}, sections = [] } = jsonImportParsed.value;

  const metaPayload = {};
  for (const k of METADATA_KEYS) {
    if (metadata[k] !== undefined) metaPayload[k] = metadata[k];
  }
  if (metadata.client?.id) metaPayload.client_id = metadata.client.id;

  let metaApplied = false;
  if (Object.keys(metaPayload).length) {
    const metaResult = await store.update(id.value, metaPayload);
    if (!metaResult.success) {
      const reasons = Object.entries(metaResult.fieldErrors || {}).map(([field, reason]) => `${field}: ${reason}`);
      // Only a refusal says that nothing was saved: after a cut, the answer is what got lost.
      const refused = metaResult.status >= 400 && metaResult.status < 500;
      jsonImportMsg.value = {
        type: 'error',
        text: refused
          ? `No se aplicó nada. ${reasons.join(' ') || metaResult.error}`
          : 'No sabemos si los datos generales se guardaron. Las secciones no se enviaron. Actualiza la página para ver cómo quedó.',
      };
      return;
    }
    metaApplied = true;
    // They are stored whatever happens to the sections: General saves all its fields, and must not send the previous ones.
    refillGeneral();
  }

  const sectionsPayload = sections.map((s) => ({
    id: s.id,
    title: s.title,
    order: s.order,
    is_enabled: s.is_enabled,
    visibility: s.visibility,
    content_json: s.content_json,
    ...(s.text_formats && Object.keys(s.text_formats).length ? { text_formats: s.text_formats } : {}),
  }));
  const secResult = await store.bulkUpdateSections(id.value, sectionsPayload);
  if (!secResult.success) {
    const detail = secResult.error || 'error desconocido';
    jsonImportMsg.value = metaApplied
      ? { type: 'error', text: `Se aplicaron los datos generales, pero fallaron las secciones: ${detail}. Corrige el JSON y vuelve a aplicar — la metadata ya está actualizada.` }
      : { type: 'error', text: `Error al aplicar las secciones: ${detail}.` };
    return;
  }

  sections.forEach((s) => takeSectionEdits(s.id));
  jsonImportMsg.value = { type: 'success', text: 'JSON aplicado correctamente.' };
  jsonImportRaw.value = '';
  jsonImportParsed.value = null;
  jsonImportFileName.value = '';
}

// ── Activity ──────────────────────────────────────────────────────────
async function onLogActivity(payload, answer) {
  const r = await store.logActivity(id.value, payload.change_type, payload.description);
  answer(r.success);
  notifyResult(r, 'Actividad registrada.', 'Error al registrar.');
}

// ── Transitions ───────────────────────────────────────────────────────
const scorecard = ref(null);
const scorecardKind = ref(null); // 'initial' | 'final'
const scorecardResend = ref(false); // repeats an email that already went
const scorecardLoading = ref(false);
const scorecardSending = ref(false);
const scorecardOpen = computed({
  get: () => scorecardKind.value !== null,
  set: (open) => { if (!open) scorecardKind.value = null; },
});
const scorecardTitle = computed(() => {
  const verb = scorecardResend.value ? 'Reenviar' : 'Enviar';
  return scorecardKind.value === 'final' ? `${verb} diagnóstico final` : `${verb} envío inicial`;
});

async function openSendFlow(kind, { resend = false } = {}) {
  if (!(await guardedExport('send'))) return;
  scorecardResend.value = resend;
  scorecardKind.value = kind;
  scorecardLoading.value = true;
  scorecard.value = null;
  const r = await store.fetchScorecard(id.value);
  scorecardLoading.value = false;
  if (r?.success) {
    scorecard.value = r.data;
  } else {
    scorecardKind.value = null;
    notify.error({ title: r?.message || 'No se pudo cargar el scorecard.', detail: r?.hint || '' });
  }
}

async function confirmScorecardSend() {
  const kind = scorecardKind.value;
  if (!kind) return;
  scorecardSending.value = true;
  const { title } = store.current;
  const resend = scorecardResend.value;
  try {
    let r;
    if (kind === 'final') r = resend ? await store.resendFinal(id.value) : await store.sendFinal(id.value);
    else r = resend ? await store.resendInitial(id.value) : await store.sendInitial(id.value);
    notifySend(r, kind, resend, title);
    // An email that did not leave keeps the modal open to try again, as an error does.
    if (r?.success && r.data?.email_delivery?.reason !== 'send_failed') {
      if (kind === 'initial') {
        const pendingExpiry = isFieldDirty('expires_at') ? form.expires_at : null;
        form.expires_at = toLocalDatetime(r.data.expires_at);
        commitBaseline(['expires_at']);
        if (pendingExpiry !== null) form.expires_at = pendingExpiry;
      }
      scorecardKind.value = null;
    }
  } finally {
    scorecardSending.value = false;
  }
}

/** A send that reached no inbox is a warning, never «entregado». */
function notifySend(result, kind, resend, about) {
  const delivery = result?.data?.email_delivery;
  if (result?.success && delivery?.ok === false) {
    // Without an answer of the mail server nobody knows whether it left.
    const title = delivery.reason === 'unconfirmed' ? 'Envío sin confirmar' : 'El correo no salió';
    notify.warning({ title, detail: [about, delivery.detail].filter(Boolean).join(': ') });
    return;
  }
  let sent = resend ? 'Envío inicial reenviado.' : 'Envío inicial entregado.';
  if (kind === 'final') sent = resend ? 'Diagnóstico final reenviado.' : 'Diagnóstico final enviado.';
  notifyResult(result, sent, 'Error al enviar.', about);
}

function onSendInitial() {
  openSendFlow('initial');
}

/** Repeats the last email that went out: the final one once it was sent. */
function onResend() {
  openSendFlow(store.current?.final_sent_at ? 'final' : 'initial', { resend: true });
}

function onMarkAnalysis() {
  requestConfirm({
    title: 'Marcar en análisis',
    message: '¿Confirmar que el cliente autorizó? Se moverá a «En negociación».',
    variant: 'warning',
    confirmText: 'Confirmar',
    onConfirm: async () => {
      const r = await store.markInAnalysis(id.value);
      notifyResult(r, 'Diagnóstico en negociación.', 'No se pudo cambiar el estado.');
    },
  });
}

function onSendFinal() {
  openSendFlow('final');
}

function onDelete() {
  requestConfirm({
    title: 'Eliminar diagnóstico',
    message: '¿Eliminar este diagnóstico? Esta acción no se puede deshacer.',
    variant: 'danger',
    confirmText: 'Eliminar',
    onConfirm: async () => {
      const r = await store.remove(id.value);
      if (r?.success) {
        // El diagnóstico ya no existe: no queda nada que guardar, y sin esto el
        // guard encadenaría un segundo modal sobre el de eliminar.
        commitBaseline();
        router.push(localePath('/panel/diagnostics'));
      } else {
        notify.error({ title: r?.message || 'Error al eliminar.', detail: r?.hint || '' });
      }
    },
  });
}

onMounted(loadDiagnostic);
// El refresh reemplaza el borrador del slug y los datos generales. Si hay cambios
// sin guardar, se pregunta antes de recargar.
usePanelRefresh(guardedReload);
onUnmounted(() => {
  pageLeft = true;
  if (jsonCopiedTimer) clearTimeout(jsonCopiedTimer);
});
</script>

<style scoped>
@keyframes tab-panel-in {
  from { opacity: 0; transform: translateY(6px); }
  to { opacity: 1; transform: translateY(0); }
}
.tab-panel {
  animation: tab-panel-in 0.25s cubic-bezier(0.22, 1, 0.36, 1);
}
@media (prefers-reduced-motion: reduce) {
  .tab-panel { animation: none; }
}
</style>
