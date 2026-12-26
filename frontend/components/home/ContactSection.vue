<template>
  <section class="w-full mt-12 px-6 lg:px-32 lg:mt-16">
    <div class="max-w-3xl mx-auto">
      <h1 ref="titleRef" class="text-2xl sm:text-3xl md:text-4xl lg:text-5xl xl:text-6xl 2xl:text-7xl font-bold text-text-brand mb-6 opacity-0">
        <span ref="waveEmoji" class="inline-block">👋</span> {{ messages?.title || 'Need a professional website?' }}
      </h1>
      
      <p ref="subtitleRef" class="text-base sm:text-xl lg:text-2xl font-light text-green-light mb-8 lg:mb-16 opacity-0">
        {{ messages?.subtitle || 'We develop custom websites, no templates. Tell us your idea and we\'ll make it real.' }}
      </p>

      <form @submit.prevent="handleSubmit" class="space-y-8 bg-surface rounded-3xl p-8 lg:p-12">
        <div ref="formField1" class="opacity-0">
          <input
            v-model="form.fullName"
            type="text"
            :placeholder="messages?.form?.fullName || 'Full name'"
            class="w-full text-lg sm:text-xl lg:text-3xl font-light text-text-brand placeholder-green-light bg-transparent border-b-2 border-border-default focus:border-border-default outline-none py-3 lg:py-4 transition-colors"
            required
          />
        </div>

        <div ref="formField2" class="opacity-0">
          <input
            v-model="form.phone"
            type="tel"
            :placeholder="messages?.form?.phone || 'Phone number'"
            class="w-full text-lg sm:text-xl lg:text-3xl font-light text-text-brand placeholder-green-light bg-transparent border-b-2 border-border-default focus:border-border-default outline-none py-3 lg:py-4 transition-colors"
            required
          />
        </div>

        <div ref="formField3" class="opacity-0">
          <input
            v-model="form.email"
            type="email"
            :placeholder="messages?.form?.email || 'Your email'"
            class="w-full text-lg sm:text-xl lg:text-3xl font-light text-text-brand placeholder-green-light bg-transparent border-b-2 border-border-default focus:border-border-default outline-none py-3 lg:py-4 transition-colors"
            required
          />
        </div>

        <div ref="formField4" class="opacity-0">
          <textarea
            v-model="form.project"
            :placeholder="messages?.form?.project || 'Tell us about your web project'"
            rows="4"
            class="w-full text-lg sm:text-xl lg:text-3xl font-light text-text-brand placeholder-green-light bg-transparent border-b-2 border-border-default focus:border-border-default outline-none py-3 lg:py-4 transition-colors resize-none"
          ></textarea>
        </div>

        <div ref="formField5" class="opacity-0">
          <label class="block text-base sm:text-xl lg:text-2xl font-light text-green-light mb-4 lg:mb-6">{{ messages?.form?.budget || 'Estimated budget' }}</label>
          <div class="flex flex-wrap gap-4">
            <button
              v-for="option in budgetOptions"
              :key="option"
              type="button"
              @click="selectBudget(option)"
              :class="[
                'px-6 py-3 text-lg lg:text-xl rounded-full border-2 transition-all duration-200',
                form.budget === option
                  ? 'bg-primary text-bone border-border-default'
                  : 'bg-transparent text-text-brand border-border-default hover:bg-primary-soft'
              ]"
            >
              {{ option }}
            </button>
          </div>
        </div>

        <div ref="formField6" class="pt-8 opacity-0">
          <button
            type="submit"
            :disabled="submitLocked"
            class="w-full lg:w-auto px-8 lg:px-12 py-4 lg:py-5 text-lg sm:text-xl lg:text-3xl font-medium bg-primary text-bone rounded-full hover:bg-primary-strong transition-colors duration-200 disabled:opacity-50 disabled:cursor-not-allowed"
          >
            <span v-if="hasSubmitted">{{ $t('contact.form.received') }}</span>
            <span v-else-if="isSubmitting">{{ messages?.form?.sending || 'Sending...' }}</span>
            <span v-else>{{ messages?.form?.submit || 'Send message' }}</span>
          </button>
        </div>

        <ContactSubmitError
          :error="submitError"
          class="text-xl lg:text-2xl font-light text-danger-strong"
        />
      </form>
    </div>
  </section>
</template>

<script setup>
import { ref, computed, onMounted } from 'vue'
import { storeToRefs } from 'pinia'
import { useLanguageStore } from '~/stores/language'
import { useContactsStore } from '~/stores/contacts'
import { useGtagConversions } from '~/composables/useGtagConversions'
import ContactSubmitError from '~/components/ContactSubmitError.vue'
import gsap from 'gsap'

import { useMessages } from '~/composables/useMessages'

const router = useRouter()
const localePath = useLocalePath()
const { messages: homeMessages } = useMessages()

const messages = computed(() => homeMessages.value?.contact_section || {})

const { currentLocale } = storeToRefs(useLanguageStore())
const contactsStore = useContactsStore()
const { isSubmitting, submitSuccess } = storeToRefs(contactsStore)
const submitError = ref(null)
// Stays locked after an accepted message, while the confirmation page opens.
const hasSubmitted = ref(false)
const submitLocked = computed(() => isSubmitting.value || hasSubmitted.value)
const { trackFormSubmission } = useGtagConversions()

const titleRef = ref(null)
const waveEmoji = ref(null)
const subtitleRef = ref(null)
const formField1 = ref(null)
const formField2 = ref(null)
const formField3 = ref(null)
const formField4 = ref(null)
const formField5 = ref(null)
const formField6 = ref(null)

const form = ref({
  fullName: '',
  phone: '',
  email: '',
  project: '',
  budget: ''
})

const budgetOptions = computed(() => {
  return messages.value?.budgetOptions || [
    '500-5K',
    '5-10K',
    '10-20K',
    '20-30K',
    '>30K'
  ]
})

const selectBudget = (option) => {
  form.value.budget = option
}

const handleSubmit = async () => {
  if (submitLocked.value) return

  submitError.value = null
  const result = await contactsStore.sendContact(form.value)
  submitError.value = result.success ? null : result.error
  console.log('Contact form result:', result)
  
  if (result.success) {
    hasSubmitted.value = true
    trackFormSubmission()
    if (typeof window !== 'undefined' && window.fbq) {
      console.log('Facebook Pixel: Contact event tracked')
      window.fbq('track', 'Contact')
    }
    const successRoute = currentLocale.value 
      ? `/${currentLocale.value}/contact-success` 
      : '/contact-success'
    
    setTimeout(() => {
      router.push(successRoute)
    }, 800)
  }
}

onMounted(() => {
  const timeline = gsap.timeline({ defaults: { ease: 'power3.out' } })
  
  timeline
    .to(titleRef.value, {
      opacity: 1,
      y: 0,
      duration: 1.2,
      ease: 'power4.out'
    })
    .to(subtitleRef.value, {
      opacity: 1,
      y: 0,
      duration: 1,
      ease: 'power3.out'
    }, '-=0.6')
    .to([
      formField1.value,
      formField2.value,
      formField3.value,
      formField4.value,
      formField5.value,
      formField6.value
    ], {
      opacity: 1,
      y: 0,
      duration: 0.8,
      stagger: 0.15,
      ease: 'power2.out'
    }, '-=0.4')
  
  gsap.to(waveEmoji.value, {
    rotation: 20,
    transformOrigin: 'bottom center',
    duration: 0.3,
    ease: 'power1.inOut',
    yoyo: true,
    repeat: 5,
    delay: 0.5
  })
})
</script>
