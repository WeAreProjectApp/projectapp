<template>
  <div>
  <ConfirmModal
    v-model="confirmState.open"
    :title="confirmState.title"
    :message="confirmState.message"
    :confirm-text="confirmState.confirmText"
    :cancel-text="confirmState.cancelText"
    :variant="confirmState.variant"
    @confirm="handleConfirmed"
    @cancel="handleCancelled"
  />
  <div v-if="proposal.module_interests_updated_at" class="mb-6 rounded-xl border border-border-default bg-surface p-5" data-testid="proposal-module-interests">
    <h2 class="text-base font-semibold text-text-brand">Módulos de interés</h2>
    <p class="mt-1 text-sm text-text-muted">El cliente quiere conversar sobre estos módulos. Actualiza el alcance y la inversión manualmente después de acordarlos.</p>
    <p class="mt-2 text-xs text-text-subtle">Última actualización: {{ new Date(proposal.module_interests_updated_at).toLocaleString('es-CO') }}</p>
    <ul v-if="proposal.module_interests?.length" class="mt-3 space-y-2">
      <li v-for="module in proposal.module_interests" :key="module.id" class="text-sm text-text-default">{{ module.name_es }} <span class="text-text-muted">· {{ module.category_es }}</span></li>
    </ul>
    <p v-else class="mt-3 text-sm text-text-muted">El cliente retiró su selección de intereses.</p>
  </div>
  <TabSplitLayout ratio="1:1" :aside-first-mobile="true">
    <template #aside>
  <!-- Editable slug (URL personalizada) -->
  <div class="bg-surface border border-border-muted rounded-xl p-4 sm:p-5 mb-4">
    <label class="text-xs font-medium text-text-muted uppercase tracking-wider" for="proposal-slug-input">
      URL personalizada
    </label>
    <div class="mt-2 flex flex-wrap items-stretch gap-2">
      <div class="flex-1 min-w-[260px] flex items-stretch rounded-lg border border-border-default bg-surface-raised focus-within:border-focus-ring focus-within:ring-1 focus-within:ring-focus-ring/30">
        <span class="px-3 flex items-center text-xs text-text-subtle border-r border-border-default select-none">/proposal/</span>
        <input
          id="proposal-slug-input"
          v-model="slugDraft"
          type="text"
          data-testid="proposal-slug-input"
          class="flex-1 bg-transparent px-3 py-2 text-sm text-text-default placeholder:text-text-subtle focus:outline-none font-mono"
          placeholder="maria-lopez"
          maxlength="120"
          @keydown.enter.prevent="saveSlug"
        />
      </div>
      <BaseButton variant="primary" size="sm" :loading="slugSaving" :disabled="slugDraft === (proposal.slug || '')" disabled-reason="Cambia la URL personalizada antes de guardarla." @click="saveSlug">
        {{ slugSaving ? 'Guardando…' : (slugSaved ? 'Guardado' : 'Guardar') }}
      </BaseButton>
      <BaseButton variant="secondary" size="sm" :title="'Regenerar desde el nombre del cliente'" @click="regenerateSlugFromName">
        Regenerar
      </BaseButton>
    </div>
    <p v-if="slugError" class="text-xs text-danger-strong mt-2">{{ slugError }}</p>
    <p v-else class="text-xs text-text-subtle mt-2">
      Solo minúsculas, números y guiones. El cliente verá esta URL en el enlace.
    </p>
  </div>

  <div
    class="mb-4 rounded-xl border border-primary/30 bg-primary-soft px-4 py-3 sm:px-5 sm:py-4 text-sm"
    aria-label="Identificación y estado de la propuesta"
  >
    <span class="inline-flex items-center gap-1 mb-3 px-2 py-0.5 rounded-full bg-primary-soft text-[10px] font-medium uppercase tracking-wider text-text-brand">
      Identificación
    </span>
    <div class="grid grid-cols-1 sm:grid-cols-2 gap-4">
      <div>
        <span class="text-text-subtle text-xs">UUID</span>
        <p class="text-text-muted font-mono text-xs mt-0.5">{{ proposal.uuid }}</p>
      </div>
      <div>
        <div class="flex items-center gap-1">
          <span class="text-text-subtle text-xs">URL pública</span>
          <BaseActionButton
            action="copy"
            :label="copyFeedback('public').label || 'Copiar URL pública'"
            :status-label="copyFeedback('public').label"
            :status-tone="copyFeedback('public').tone"
            @click="copyUrl"
            class="-my-1 text-text-subtle hover:text-text-brand"
          />
        </div>
        <p class="mt-0.5">
          <a :href="'/proposal/' + publicIdentifier" target="_blank" rel="noopener noreferrer" class="text-text-brand hover:underline text-xs break-all">
            /proposal/{{ publicIdentifier }}
          </a>
        </p>
        <div v-for="link in proposalModeLinks" :key="link.mode" class="mt-2">
          <div class="flex items-center gap-1">
            <span class="text-text-subtle text-xs">{{ link.labelUrl }}</span>
            <BaseActionButton
              action="copy"
              :label="copyFeedback(link.mode).label || `Copiar ${link.labelUrl}`"
              :status-label="copyFeedback(link.mode).label"
              :status-tone="copyFeedback(link.mode).tone"
              @click="copyModeUrl(link.mode)"
              class="-my-1 text-text-subtle hover:text-text-brand"
            />
          </div>
          <p class="mt-0.5">
            <a :href="'/proposal/' + publicIdentifier + '?mode=' + link.mode" target="_blank" rel="noopener noreferrer" class="text-text-brand hover:underline text-xs break-all">
              /proposal/{{ publicIdentifier }}?mode={{ link.mode }}
            </a>
          </p>
        </div>
      </div>
      <div>
        <span class="text-text-subtle text-xs">Vistas</span>
        <p class="text-text-muted mt-0.5">{{ proposal.view_count }}</p>
      </div>
      <div>
        <span class="text-text-subtle text-xs">Enviada</span>
        <p class="text-text-muted mt-0.5">
          {{ proposal.sent_at ? new Date(proposal.sent_at).toLocaleDateString('es-CO', { day: 'numeric', month: 'long', year: 'numeric' }) : '—' }}
        </p>
      </div>
      <div v-if="proposal.platform_onboarding_completed_at">
        <span class="text-text-subtle text-xs">Plataforma lanzada</span>
        <p class="text-text-muted mt-0.5 text-xs">
          {{ new Date(proposal.platform_onboarding_completed_at).toLocaleDateString('es-CO', { day: 'numeric', month: 'long', year: 'numeric', hour: '2-digit', minute: '2-digit' }) }}
        </p>
      </div>
      <div v-if="showOriginalPdfDownloads">
        <span class="text-text-subtle text-xs">PDFs</span>
        <div class="flex items-center gap-3 mt-0.5 flex-wrap">
          <PanelDownloadLink :url="'/api/proposals/' + proposal.id + '/pdf/'"
            filename="propuesta-comercial.pdf" variant="link" label="Propuesta comercial" />
          <span class="text-text-subtle text-xs">|</span>
          <PanelDownloadLink :url="'/api/proposals/' + proposal.id + '/pdf/?doc=technical'"
            filename="detalle-tecnico.pdf" variant="link" label="Detalle técnico" />
        </div>
      </div>
      <div class="sm:col-span-2">
        <div class="flex items-start gap-6 flex-wrap">
          <div>
            <div class="flex items-center gap-1">
              <span class="text-text-subtle text-xs">Estado activo</span>
              <BaseTooltip position="right">
                <template #trigger>
                  <QuestionMarkCircleIcon class="w-3 h-3 text-text-subtle hover:text-text-muted transition-colors" />
                </template>
                {{ tt.activeStatus }}
              </BaseTooltip>
            </div>
            <div class="flex items-center gap-2 mt-1">
              <BaseToggle
                :model-value="proposal.is_active"
                size="sm"
                aria-label="Activar propuesta"
                @update:model-value="emit('toggle-active')"
              />
              <span class="text-xs" :class="proposal.is_active ? 'text-text-brand' : 'text-text-subtle'">
                {{ proposal.is_active ? 'Activa' : 'Inactiva' }}
              </span>
            </div>
          </div>
          <div>
            <div class="flex items-center gap-1">
              <span class="text-text-subtle text-xs">Automatizaciones</span>
              <BaseTooltip position="right">
                <template #trigger>
                  <QuestionMarkCircleIcon class="w-3 h-3 text-text-subtle hover:text-text-muted transition-colors" />
                </template>
                {{ tt.automations }}
              </BaseTooltip>
            </div>
            <div class="flex items-center gap-2 mt-1">
              <!-- ON = automations running (knob right, like "Estado activo");
                   the stored field is the negation (automations_paused). -->
              <BaseToggle
                :model-value="!form.automations_paused"
                size="sm"
                aria-label="Activar automatizaciones"
                @update:model-value="emit('toggle-automations')"
              />
              <span class="text-xs" :class="form.automations_paused ? 'text-warning-strong' : 'text-text-brand'">
                {{ form.automations_paused ? '⏸ Pausadas' : 'Activas' }}
              </span>
            </div>
            <p class="text-[10px] text-text-subtle mt-1">Pausar emails automáticos (recordatorio, urgencia, inactividad).</p>
          </div>
          <div>
            <div class="flex items-center gap-1">
              <span class="text-text-subtle text-xs">Contrato y condiciones</span>
              <BaseTooltip position="right">
                <template #trigger>
                  <QuestionMarkCircleIcon class="w-3 h-3 text-text-subtle hover:text-text-muted transition-colors" />
                </template>
                Muestra al cliente la plantilla contractual global vigente, enmascarada y sin firmas. Solo está disponible en propuestas en español.
              </BaseTooltip>
            </div>
            <div class="flex items-center gap-2 mt-1">
              <BaseToggle
                :model-value="form.show_contract_terms"
                :disabled="form.language !== 'es'"
                disabled-reason="El contrato y las condiciones solo están disponibles para propuestas en español."
                size="sm"
                aria-label="Mostrar contrato y condiciones"
                data-testid="proposal-contract-terms-toggle"
                @update:model-value="emit('toggle-contract-terms')"
              />
              <span
                class="text-xs"
                :class="form.show_contract_terms && form.language === 'es' ? 'text-text-brand' : 'text-text-subtle'"
              >
                {{ form.language !== 'es' ? 'No disponible en inglés' : (form.show_contract_terms ? 'Visible' : 'Oculto') }}
              </span>
            </div>
            <p class="text-[10px] text-text-subtle mt-1">No modifica el prompt ni las secciones JSON de la propuesta.</p>
          </div>
          <ProposalExplainerToggle
            :proposal="proposal"
            :model-value="form.show_explainer_video"
            :language="form.language"
            :show-legal="form.show_contract_terms"
            :saving="proposalStore.isUpdating"
            @update:model-value="emit('toggle-explainer-video', $event)"
          />
        </div>
      </div>
    </div>
  </div>

  <div data-testid="general-finance-sidebar" class="bg-surface border border-border-muted rounded-xl p-4 sm:p-5 mb-4 space-y-5">
    <h3 class="text-xs font-medium text-text-muted uppercase tracking-wider">
      Inversión, pagos y hosting
    </h3>
    <div data-testid="general-finance-investment-card" class="grid grid-cols-1 sm:grid-cols-2 gap-4">
      <div>
        <label class="block text-sm font-medium text-text-default mb-1">Inversión total</label>
        <BaseCurrencyInput v-model="form.total_investment" :decimals="2" data-testid="general-finance-total-investment" />
      </div>
      <div>
        <label class="block text-sm font-medium text-text-default mb-1">Moneda</label>
        <BaseSelect
          v-model="form.currency"
          data-testid="general-finance-currency"
          :options="[{ value: 'COP', label: 'COP' }, { value: 'USD', label: 'USD' }]"
        />
      </div>
    </div>
    <div v-if="investmentSection" class="bg-primary-soft border border-primary/30 rounded-xl px-4 py-3">
      <label class="block text-sm font-medium text-text-brand mb-2">Porcentajes de pago (sección Inversión)</label>
      <div v-if="investmentPaymentPercentages.length" class="grid grid-cols-1 sm:grid-cols-3 gap-3">
        <label
          v-for="(_, idx) in investmentPaymentPercentages"
          :key="`payment-percent-${idx}`"
          class="block"
        >
          <span class="block text-xs text-text-brand mb-1">Pago {{ idx + 1 }}</span>
          <div class="flex items-center gap-2">
            <BaseInput
              v-model.number="investmentPaymentPercentages[idx]"
              type="number"
              size="sm"
              min="0"
              max="100"
              step="0.01"
              @blur="emit('normalize-payment-percentage', idx)"
            />
            <span class="text-sm text-text-brand">%</span>
          </div>
          <span
            v-if="form.total_investment > 0 && investmentPaymentPercentages[idx] > 0"
            class="block text-xs text-text-brand mt-1 font-medium"
          >
            {{ paymentAmounts[idx] }}
          </span>
        </label>
      </div>
      <p v-else class="text-xs text-text-brand">No se detectaron porcentajes en "Secciones → Inversión → Opciones de pago".</p>
      <p class="text-xs text-text-brand mt-2">Se sincroniza con los porcentajes definidos en "Secciones → Inversión → Opciones de pago".</p>
    </div>
    <div data-testid="general-finance-hosting-card">
      <div class="flex items-center gap-1.5 mb-1">
        <label class="block text-sm font-medium text-text-default">Hosting (% de inversión total)</label>
        <BaseTooltip position="right">
          <template #trigger>
            <QuestionMarkCircleIcon class="w-3.5 h-3.5 text-text-subtle hover:text-text-muted transition-colors" />
          </template>
          {{ tt.hostingPercent }}
        </BaseTooltip>
      </div>
      <div class="flex items-center gap-3">
        <BaseInput
          v-model.number="form.hosting_percent"
          data-testid="general-finance-hosting-percent"
          type="number"
          min="0"
          max="100"
          class="w-32"
        />
        <span class="text-sm text-text-muted">%</span>
      </div>
      <div v-if="form.hosting_percent > 0 && form.total_investment > 0" class="mt-3 bg-info-soft border border-info-strong/30 rounded-xl overflow-hidden">
        <div class="px-4 py-2 text-[11px] uppercase tracking-wider text-info-strong border-b border-info-strong/20">
          Precio que verá el cliente (por mes)
        </div>
        <div class="grid grid-cols-[1fr_auto_auto] gap-x-4 text-sm divide-y divide-info-strong/20">
          <div class="px-4 py-2 text-info-strong font-medium">Base mensual</div>
          <div class="px-4 py-2 text-info-strong font-semibold text-right whitespace-nowrap">
            ${{ hostingMonthlyBase.toLocaleString() }} {{ form.currency }}/mes
          </div>
          <div class="px-4 py-2 text-[11px] text-info-strong text-right whitespace-nowrap">referencia</div>

          <div class="px-4 py-2 text-info-strong font-medium">
            Cada 9 meses
            <span v-if="form.hosting_discount_nine_month" class="ml-1 text-xs text-text-brand font-normal">({{ form.hosting_discount_nine_month }}% dcto)</span>
          </div>
          <div class="px-4 py-2 font-semibold text-right whitespace-nowrap"
               :class="form.hosting_discount_nine_month ? 'text-text-brand' : 'text-info-strong'">
            ${{ hostingMonthlyWithDiscount(form.hosting_discount_nine_month).toLocaleString() }} {{ form.currency }}/mes
          </div>
          <div class="px-4 py-2 text-[11px] text-info-strong text-right whitespace-nowrap">
            total ${{ hostingPeriodTotal(form.hosting_discount_nine_month, 9).toLocaleString() }} {{ form.currency }} / 9 meses
          </div>

          <div class="px-4 py-2 text-info-strong font-medium">
            Semestral
            <span v-if="form.hosting_discount_semiannual" class="ml-1 text-xs text-text-brand font-normal">({{ form.hosting_discount_semiannual }}% dcto)</span>
          </div>
          <div class="px-4 py-2 font-semibold text-right whitespace-nowrap"
               :class="form.hosting_discount_semiannual ? 'text-text-brand' : 'text-info-strong'">
            ${{ hostingMonthlyWithDiscount(form.hosting_discount_semiannual).toLocaleString() }} {{ form.currency }}/mes
          </div>
          <div class="px-4 py-2 text-[11px] text-info-strong text-right whitespace-nowrap">
            total ${{ hostingPeriodTotal(form.hosting_discount_semiannual, 6).toLocaleString() }} / 6 meses
          </div>

          <div class="px-4 py-2 text-info-strong font-medium">
            Trimestral
            <span v-if="form.hosting_discount_quarterly" class="ml-1 text-xs text-text-brand font-normal">({{ form.hosting_discount_quarterly }}% dcto)</span>
          </div>
          <div class="px-4 py-2 font-semibold text-right whitespace-nowrap"
               :class="form.hosting_discount_quarterly ? 'text-text-brand' : 'text-info-strong'">
            ${{ hostingMonthlyWithDiscount(form.hosting_discount_quarterly).toLocaleString() }} {{ form.currency }}/mes
          </div>
          <div class="px-4 py-2 text-[11px] text-info-strong text-right whitespace-nowrap">
            total ${{ hostingPeriodTotal(form.hosting_discount_quarterly, 3).toLocaleString() }} / 3 meses
          </div>
        </div>
      </div>
      <p class="text-xs text-text-subtle mt-1">Sincronizado automáticamente con el Plan de Hosting que ve el cliente en "Tu inversión y cómo pagar".</p>
    </div>
    <div data-testid="general-finance-discounts-card" class="grid grid-cols-1 sm:grid-cols-3 gap-4">
      <div>
        <label class="block text-sm font-medium text-text-default mb-1">Dcto. 9 meses (%)</label>
        <BaseInput
          v-model.number="form.hosting_discount_nine_month"
          data-testid="general-finance-nine-month-discount"
          type="number"
          min="0"
          max="100"
          class="w-32"
        />
      </div>
      <div>
        <label class="block text-sm font-medium text-text-default mb-1">Dcto. semestral (%)</label>
        <BaseInput
          v-model.number="form.hosting_discount_semiannual"
          data-testid="general-finance-semiannual-discount"
          type="number"
          min="0"
          max="100"
          class="w-32"
        />
      </div>
      <div>
        <label class="block text-sm font-medium text-text-default mb-1">Dcto. trimestral (%)</label>
        <BaseInput
          v-model.number="form.hosting_discount_quarterly"
          data-testid="general-finance-quarterly-discount"
          type="number"
          min="0"
          max="100"
          class="w-32"
        />
      </div>
    </div>
  </div>

    </template>

    <template #main>
  <!-- Editable form -->
  <form class="bg-surface rounded-xl shadow-sm border border-border-muted" @submit.prevent="emit('update')">
    <div class="p-4 sm:p-8 space-y-6">
    <div>
      <label for="proposal-general-title" class="block text-sm font-medium text-text-default mb-1">Título</label>
      <BaseInput id="proposal-general-title" v-model="form.title" type="text" required />
    </div>
    <div class="grid grid-cols-1 sm:grid-cols-2 gap-4">
      <div>
        <label class="block text-sm font-medium text-text-default mb-1">Tipo de proyecto</label>
        <BaseChoiceSelect v-model="form.project_type" :options="projectTypeOptions" aria-label="Tipo de proyecto" />
        <BaseInput
          v-if="form.project_type === 'other'"
          v-model="form.project_type_custom"
          type="text"
          placeholder="Especificar tipo de proyecto..."
          class="mt-2"
        />
      </div>
      <div>
        <label class="block text-sm font-medium text-text-default mb-1">Tipo de mercado</label>
        <BaseChoiceSelect v-model="form.market_type" :options="marketTypeOptions" aria-label="Tipo de mercado" />
        <BaseInput
          v-if="form.market_type === 'other'"
          v-model="form.market_type_custom"
          type="text"
          placeholder="Especificar tipo de mercado..."
          class="mt-2"
        />
      </div>
    </div>
    <div>
      <label class="block text-sm font-medium text-text-default mb-1">Idioma</label>
      <BaseChoiceSelect
        v-model="form.language"
        aria-label="Idioma"
        :options="[{ value: 'es', label: 'Español' }, { value: 'en', label: 'English' }]"
      />
      <p class="text-xs text-text-subtle mt-1">Solo afecta los títulos por defecto al crear. Cambiar aquí no regenera las secciones existentes.</p>
    </div>
    <div data-testid="proposal-general-client">
      <label v-if="!proposal.linked_project" for="proposal-general-client-picker" class="mb-1 block text-sm font-medium text-text-default">
        {{ $t('panelUsability.proposalClient.label') }}
      </label>
      <ClientAutocomplete
        v-if="!proposal.linked_project"
        :model-value="client?.id ?? null"
        :initial-label="client?.name ?? ''"
        :placeholder="$t('panelUsability.proposalClient.search')"
        :clear-label="$t('panelUsability.proposalClient.clear')"
        :disabled="proposalStore.isUpdating"
        :show-linked-hint="false"
        input-id="proposal-general-client-picker"
        test-id="proposal-general-client-picker"
        @select="emit('client-selected', $event)"
      />
      <p v-else class="text-sm text-text-muted" data-testid="proposal-general-client-locked">
        {{ $t('panelUsability.proposalClient.linkedProject') }}
      </p>
      <dl v-if="client" class="mt-2 grid grid-cols-1 gap-2 text-sm sm:grid-cols-2" aria-live="polite">
        <div>
          <dt class="text-text-muted">{{ $t('panelUsability.proposalClient.label') }}</dt>
          <dd class="break-words" data-testid="proposal-general-client-name">{{ client.name }}</dd>
        </div>
        <div>
          <dt class="text-text-muted">{{ $t('panelUsability.proposalClient.email') }}</dt>
          <dd class="break-words" data-testid="proposal-general-client-email">
            {{ registeredClientEmail || $t('panelUsability.proposalClient.emailMissing') }}
          </dd>
        </div>
        <div v-if="client.phone">
          <dt class="text-text-muted">{{ $t('panelUsability.proposalClient.phone') }}</dt>
          <dd class="break-words">{{ client.phone }}</dd>
        </div>
        <div v-if="client.company">
          <dt class="text-text-muted">{{ $t('panelUsability.proposalClient.company') }}</dt>
          <dd class="break-words">{{ client.company }}</dd>
        </div>
      </dl>
      <BaseAlert v-if="signerNotice" variant="warning" class="mt-2" data-testid="proposal-general-contract-signer-notice">
        {{ signerNotice }}
      </BaseAlert>
    </div>
    <div>
      <div class="flex items-center gap-1.5 mb-1">
        <label class="block text-sm font-medium text-text-default">Fecha de expiración</label>
        <BaseTooltip position="right">
          <template #trigger>
            <QuestionMarkCircleIcon class="w-3.5 h-3.5 text-text-subtle hover:text-text-muted transition-colors" />
          </template>
          {{ tt.expirationDate }}
        </BaseTooltip>
      </div>
      <div class="flex items-center gap-2">
        <BaseInput
          v-model="form.expires_at"
          data-testid="proposal-expiry-date"
          type="datetime-local"
          class="flex-1"
        />
        <BaseInput
          v-model.number="expiryDaysInput"
          data-testid="proposal-expiry-days"
          type="number"
          min="1"
          max="365"
          class="w-20 text-center"
        />
        <span class="text-xs text-text-subtle whitespace-nowrap">días</span>
      </div>
    </div>
    <div class="grid grid-cols-1 sm:grid-cols-2 gap-4">
      <div>
        <label class="block text-sm font-medium text-text-default mb-1">Recordatorio (días después de enviar)</label>
        <BaseInput v-model.number="form.reminder_days" type="number" min="0" max="365" />
        <p class="text-xs text-text-subtle mt-1">Se enviará un email recordatorio al cliente X días después de enviar la propuesta.</p>
      </div>
      <div>
        <label class="block text-sm font-medium text-text-default mb-1">Urgencia (días después de enviar)</label>
        <BaseInput v-model.number="form.urgency_reminder_days" type="number" min="0" max="365" />
        <p class="text-xs text-text-subtle mt-1">Se enviará un email de urgencia X días después de enviar (incluye descuento si % > 0).</p>
      </div>
    </div>
    <div>
      <div class="flex items-center gap-1.5 mb-1">
        <label class="block text-sm font-medium text-text-default">Descuento (%)</label>
        <BaseTooltip position="right">
          <template #trigger>
            <QuestionMarkCircleIcon class="w-3.5 h-3.5 text-text-subtle hover:text-text-muted transition-colors" />
          </template>
          {{ tt.discount }}
        </BaseTooltip>
      </div>
      <BaseInput
        v-model.number="form.discount_percent"
        data-testid="general-finance-general-discount"
        type="number"
        min="0"
        max="100"
      />
      <p class="text-xs text-text-subtle mt-1">0 = sin descuento en email de urgencia.</p>
    </div>

    </div>

    <!-- Sticky action bar -->
    <div class="sticky bottom-0 rounded-b-xl bg-surface/95 backdrop-blur-sm border-t border-border-muted px-4 sm:px-5 py-3 shadow-[0_-4px_6px_-1px_rgba(0,0,0,0.05)] z-20">
      <div class="flex flex-col-reverse sm:flex-row sm:flex-wrap sm:items-center gap-2 sm:gap-3">
        <div class="flex items-center gap-2 sm:gap-3 w-full sm:w-auto">
          <BaseButton
            type="submit"
            variant="primary"
            size="md"
            :loading="proposalStore.isUpdating"
            :disabled="proposalStore.isUpdating"
            data-testid="proposal-edit-submit"
            class="flex-1 sm:flex-none"
          >
            {{ proposalStore.isUpdating ? 'Guardando...' : 'Guardar Cambios' }}
          </BaseButton>

          <BaseButton
            variant="secondary"
            size="md"
            data-testid="proposal-actions-menu"
            aria-label="Acciones de la propuesta"
            title="Más acciones"
            class="!w-10 !h-10 !p-0 flex-shrink-0"
            @click="emit('open-actions')"
          >
          <BaseActionIcon action="more" />
          </BaseButton>
        </div>

        <BaseButton
          v-if="nextAction"
          type="button"
          variant="primary"
          size="md"
          :disabled="nextAction.disabled"
          :title="nextAction.disabled ? 'El lanzamiento a la plataforma ya está en curso. Espera a que termine.' : undefined"
          :data-testid="'proposal-next-action-' + nextAction.key"
          class="w-full sm:w-auto sm:ml-auto shadow-sm"
          @click="emit('next-action')"
        >
          {{ nextAction.label }}
        </BaseButton>
      </div>
    </div>
  </form>
    </template>
  </TabSplitLayout>
  </div>
</template>

<script setup>
import BaseAlert from '~/components/base/BaseAlert.vue';
import BaseChoiceSelect from '~/components/base/BaseChoiceSelect.vue';
import PanelDownloadLink from '~/components/panel/PanelDownloadLink.vue';
import ClientAutocomplete from '~/components/ui/ClientAutocomplete.vue';
import { computed, ref, watch } from 'vue';
import {
  QuestionMarkCircleIcon,
} from '@heroicons/vue/24/outline';
import ProposalExplainerToggle from '~/components/panel/proposal/ProposalExplainerToggle.vue';
import TabSplitLayout from '~/components/panel/TabSplitLayout.vue';
import { PROPOSAL_STATUS } from '~/stores/proposals_constants';
import { useProposalStore } from '~/stores/proposals';
import { useClipboardFeedback } from '~/composables/useClipboardFeedback';
import { useConfirmModal } from '~/composables/useConfirmModal';
import { usePanelNotify } from '~/composables/usePanelNotify';
import { useTooltipTexts } from '~/composables/useTooltipTexts';
import { isLinkShared } from '~/utils/clientLink';
import { contractSignerNotice } from '~/utils/contractSigner';
import { randomLinkLetters, toLinkWithLetters } from '~/utils/slugify';
import { getExpiryDays, expiryFromDays } from '~/utils/proposalExpiry';

const projectTypeOptions = [
  ["", "— Sin definir —"],
  ["website", "Sitio Web"],
  ["ecommerce", "E-commerce"],
  ["webapp", "Aplicación Web"],
  ["landing", "Landing Page"],
  ["redesign", "Rediseño"],
  ["mobile_app", "App Móvil"],
  ["branding", "Branding / Identidad Visual"],
  ["cms", "Sistema CMS"],
  ["portal", "Portal / Intranet"],
  ["api_integration", "Integración de APIs"],
  ["marketplace", "Marketplace"],
  ["erp", "Sistema ERP / Administrativo"],
  ["booking", "Sistema de Reservas"],
  ["dashboard", "Dashboard / Reportes"],
  ["crm", "Sistema CRM"],
  ["saas", "SaaS / Plataforma"],
  ["chatbot", "Chatbot / Asistente Virtual"],
  ["ai_tool", "Herramienta con IA"],
  ["automation", "Automatización / RPA"],
  ["data_analytics", "Analítica de Datos / BI"],
  ["plugin_extension", "Plugin / Extensión"],
  ["other", "Otro"],
].map(([value, label]) => ({ value, label }));

const marketTypeOptions = [
  ["", "— Sin definir —"],
  ["b2b", "B2B"],
  ["b2c", "B2C"],
  ["saas", "SaaS"],
  ["retail", "Retail"],
  ["services", "Servicios profesionales"],
  ["health", "Salud"],
  ["education", "Educación"],
  ["real_estate", "Inmobiliaria"],
  ["fintech", "Fintech / Finanzas"],
  ["restaurant", "Restaurantes / F&B"],
  ["tourism", "Turismo / Hospitalidad"],
  ["logistics", "Logística / Transporte"],
  ["sports", "Deportes / Fitness"],
  ["legal", "Servicios Legales / Jurídico"],
  ["construction", "Construcción / Arquitectura"],
  ["media", "Medios / Entretenimiento"],
  ["ngo", "ONG / Sector Público"],
  ["agriculture", "Agro / Tecnología Agrícola"],
  ["tech", "Tecnología / Software"],
  ["consulting", "Consultoría / Asesoría"],
  ["automotive", "Automotriz"],
  ["fashion", "Moda / Textil"],
  ["beauty", "Belleza / Cuidado Personal"],
  ["manufacturing", "Manufactura / Industrial"],
  ["energy", "Energía / Utilities"],
  ["gaming", "Videojuegos / Gaming"],
  ["other", "Otro"],
].map(([value, label]) => ({ value, label }));

const props = defineProps({
  proposal: { type: Object, required: true },
  /** Page-owned reactive form — fields bind via v-model on this shared object. */
  form: { type: Object, required: true },
  selectedClient: { type: Object, default: null },
  /** getProposalNextAction result decorated by the page (launch pending state). */
  nextAction: { type: Object, default: null },
  hasDocumentsTab: { type: Boolean, default: false },
  /** Page-owned editable percentages array (synced into the investment section on save). */
  investmentPaymentPercentages: { type: Array, default: () => [] },
  paymentAmounts: { type: Array, default: () => [] },
});

// Original proposal PDFs remain separate from the formalization documents.
const showOriginalPdfDownloads = computed(() =>
  !props.hasDocumentsTab || [
    PROPOSAL_STATUS.DRAFT,
    PROPOSAL_STATUS.EXPIRED,
    PROPOSAL_STATUS.FINISHED,
  ].includes(props.proposal.status),
);

const emit = defineEmits([
  'update',
  'toggle-automations',
  'open-email-preview',
  'toggle-active',
  'toggle-contract-terms',
  'toggle-explainer-video',
  'next-action',
  'open-actions',
  'client-selected',
  'normalize-payment-percentage',
]);

const proposalStore = useProposalStore();
const notify = usePanelNotify();
const clipboardFeedback = useClipboardFeedback();
const { confirmState, requestConfirm, handleConfirmed, handleCancelled } = useConfirmModal();
const { proposalEdit: tt } = useTooltipTexts();

// The shared form keeps unsaved commercial edits in sync with the page.
const proposal = computed(() => props.proposal);
const form = props.form;
const client = computed(() => {
  const savedClient = props.proposal.client ?? null;
  return props.proposal.linked_project ? savedClient : props.selectedClient ?? savedClient;
});
const registeredClientEmail = computed(() => client.value?.is_email_placeholder ? '' : client.value?.email);
// Said before saving, while the client can still be put back.
const signerNotice = computed(() => (
  client.value?.id === props.proposal.client?.id
    ? ''
    : contractSignerNotice(props.proposal.contract_signer_on_client_change)
));

const investmentSection = computed(() =>
  (props.proposal?.sections || []).find(s => s.section_type === 'investment') || null
);

const proposalModeLinks = computed(() => {
  const links = [
    { label: 'Propuesta completa', labelUrl: 'URL propuesta completa', mode: 'detailed' },
    { label: 'Detalle técnico', labelUrl: 'URL detalle técnico', mode: 'technical' },
  ];
  if (proposal.value?.language === 'es' && proposal.value?.show_contract_terms) {
    links.push({
      label: 'Contrato y condiciones',
      labelUrl: 'URL contrato y condiciones',
      mode: 'legal',
    });
  }
  return links;
});

// The slug of a proposal that never reached a client only opens for the team, so
// its shareable link carries the UUID. Same rule as `public_url` in the backend.
const publicIdentifier = computed(() => {
  const { slug, uuid } = proposal.value || {};
  return (isLinkShared(proposal.value) ? slug || uuid : uuid) || '';
});

async function copyUrl() {
  const url = `${window.location.origin}/proposal/${publicIdentifier.value}`;
  await clipboardFeedback.copyText({
    key: 'public',
    text: url,
    successLabel: 'Copiado: URL pública',
    errorLabel: 'No se pudo copiar la URL',
    onError: notifyCopyError,
  });
}

async function copyModeUrl(mode) {
  const url = `${window.location.origin}/proposal/${publicIdentifier.value}?mode=${mode}`;
  const link = proposalModeLinks.value.find((candidate) => candidate.mode === mode);
  await clipboardFeedback.copyText({
    key: mode,
    text: url,
    successLabel: `Copiado: ${link?.labelUrl || 'URL de la propuesta'}`,
    errorLabel: 'No se pudo copiar la URL',
    onError: notifyCopyError,
  });
}

function copyFeedback(key) {
  return clipboardFeedback.feedbackFor(key);
}

function notifyCopyError() {
  notify.error({
    title: 'No se pudo copiar la URL',
    detail: 'Tu navegador bloqueó el acceso al portapapeles.',
  });
}

// Editable slug UI state
const slugDraft = ref('');
const slugError = ref('');
const slugSaving = ref(false);
const slugSaved = ref(false);
const slugRegex = /^[a-z0-9]+(?:-[a-z0-9]+)*$/;
let regeneratedSlug = null;

watch(
  () => proposal.value?.slug,
  (value, previous) => {
    // Saving another client can make the link again: an address typed and not saved yet stays.
    // The one that «Regenerar» wrote does not: it names the client the proposal had.
    if ([previous || '', regeneratedSlug].includes(slugDraft.value)) slugDraft.value = value || '';
  },
  { immediate: true },
);

// The same shape the server gives a new link: the name and its own random letters.
async function regenerateSlugFromName() {
  if (isLinkShared(proposal.value)) {
    const confirmed = await requestConfirm({
      title: 'Regenerar URL personalizada',
      message: 'Esta propuesta ya se envió. Si cambias la dirección, el enlace que tiene el cliente deja de abrir.',
      variant: 'warning',
      confirmText: 'Regenerar',
      cancelText: 'Cancelar',
    });
    if (!confirmed) return;
  }
  regeneratedSlug = toLinkWithLetters(
    proposal.value?.client_name, randomLinkLetters(), { fallback: 'propuesta' },
  );
  slugDraft.value = regeneratedSlug;
  slugError.value = '';
}

async function saveSlug() {
  const value = (slugDraft.value || '').trim();
  slugError.value = '';
  slugSaved.value = false;
  if (value === (proposal.value?.slug || '')) return;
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
    const result = await proposalStore.updateProposal(proposal.value.id, { slug: value });
    if (result?.success) {
      slugDraft.value = proposal.value?.slug || value;
      slugSaved.value = true;
      setTimeout(() => { slugSaved.value = false; }, 2000);
    } else {
      slugError.value = result?.errors?.slug?.[0]
        || result?.error
        || 'No se pudo guardar la URL personalizada.';
    }
  } finally {
    slugSaving.value = false;
  }
}

const expiryDaysInput = computed({
  get: () => getExpiryDays(form.expires_at),
  set: (days) => {
    form.expires_at = expiryFromDays(days, form.expires_at);
  },
});

// Must match Investment.vue's hostingTwelveMonthReference / computedBillingTiers so admin preview
// shows the exact same numbers the client will see (avoids rounding drift).
// The manually agreed investment is the basis for both previews.
const hostingTwelveMonthReference = computed(() => {
  const basis = Number(form.total_investment) || 0;
  const percent = Number(form.hosting_percent) || 0;
  return Math.round(basis * percent / 100);
});
const hostingMonthlyBase = computed(() =>
  Math.round(hostingTwelveMonthReference.value / 12)
);
function hostingMonthlyWithDiscount(discountPercent) {
  return Math.round(hostingMonthlyBase.value * (100 - (discountPercent || 0)) / 100);
}
function hostingPeriodTotal(discountPercent, months) {
  return hostingMonthlyWithDiscount(discountPercent) * months;
}
</script>
