<template>
  <section class="contract-section mt-12 mb-16 lg:mb-40 px-3 lg:px-32 lg:mt-16">
    <div class="max-w-7xl mx-auto">
      
      <!-- Grid: 3 columns, first empty, second and third merged -->
      <div class="grid grid-cols-1 lg:grid-cols-3 gap-6">
        
        <!-- Column 1: Video with Play Reel button -->
        <div class="hidden lg:block">
          <div class="relative rounded-3xl overflow-hidden h-full min-h-[500px] bg-primary">
            <!-- Looping video, played only while the card is on screen -->
            <video
              ref="cardVideo"
              :src="videoMobile"
              loop
              muted
              playsinline
              preload="none"
              class="absolute inset-0 w-full h-full object-cover"
            ></video>
            
            <!-- Play Reel Button -->
            <div class="absolute bottom-8 left-1/2 transform -translate-x-1/2 z-10">
              <button
                @click="openVideoModal"
                class="bg-black/40 backdrop-blur-md text-white px-6 py-3 rounded-full font-semibold hover:bg-black/50 transition-all flex items-center gap-2"
              >
                <svg class="w-5 h-5" fill="currentColor" viewBox="0 0 20 20">
                  <path d="M6.3 2.841A1.5 1.5 0 004 4.11V15.89a1.5 1.5 0 002.3 1.269l9.344-5.89a1.5 1.5 0 000-2.538L6.3 2.84z"/>
                </svg>
                {{ messages?.contract?.playReel || 'Play Reel' }}
              </button>
            </div>
          </div>
        </div>

        <!-- Columns 2-3: Card with background image -->
        <div class="lg:col-span-2">
          <div 
            class="contract-card rounded-3xl p-8 lg:p-12 relative overflow-hidden min-h-[500px] bg-cover bg-center"
            :style="{ backgroundImage: `url(${cardBgImage})` }"
          >
            <!-- Content -->
            <div class="relative z-10 text-white h-full flex flex-col justify-between">
              
              <!-- Header -->
              <div>
                <h2 class="text-2xl sm:text-3xl md:text-4xl lg:text-5xl xl:text-6xl 2xl:text-7xl font-bold mb-4">
                  <span ref="typewriterText" class="inline-block typewriter-cursor"></span><br>
                  Design
                </h2>
                
                <!-- Custom Quote -->
                <div class="mb-8">
                  <p class="text-base sm:text-xl lg:text-2xl mt-2">{{ messages?.contract?.priceSubtitle || 'Tailored to your project. Get a custom quote.' }}</p>
                </div>
              </div>

              <!-- Features Box -->
              <div class="bg-white/10 backdrop-blur-sm rounded-2xl p-6 lg:p-8">
                <h3 class="text-lg font-semibold mb-6 opacity-90">{{ messages?.contract?.featuresTitle || 'What\'s Included' }}</h3>
                
                <div class="grid grid-cols-1 md:grid-cols-2 gap-4">
                  <!-- Left column features -->
                  <div class="space-y-3">
                    <p class="text-sm lg:text-base">{{ messages?.contract?.feature1 || 'Custom UI/UX Design' }}</p>
                    <p class="text-sm lg:text-base">{{ messages?.contract?.feature2 || 'Full-Stack Development' }}</p>
                    <p class="text-sm lg:text-base">{{ messages?.contract?.feature3 || 'Strategy & Consultation' }}</p>
                  </div>
                  
                  <!-- Right column features -->
                  <div class="space-y-3">
                    <p class="text-sm lg:text-base">{{ messages?.contract?.feature4 || 'Responsive & Mobile-First' }}</p>
                    <p class="text-sm lg:text-base">{{ messages?.contract?.feature5 || 'QA Testing & Optimization' }}</p>
                    <p class="text-sm lg:text-base">{{ messages?.contract?.feature6 || 'Dedicated Project Support' }}</p>
                  </div>
                </div>

                <!-- CTA Button -->
                <div class="mt-8 flex justify-end">
                  <button 
                    class="px-6 py-3 bg-accent text-black rounded-full font-semibold text-base hover:bg-lemon/90 transition-all hover:scale-105 shadow-md hover:shadow-lg flex items-center gap-2"
                    data-cal-link="projectapp/discovery-call-projectapp"
                    data-cal-namespace="discovery-call-projectapp"
                    data-cal-config='{"layout":"week_view","theme":"dark"}'
                  >
                    {{ messages?.contract?.cta || "Let's Talk" }}
                    <span class="text-xl">•</span>
                  </button>
                </div>
              </div>

            </div>
          </div>
        </div>

      </div>
    </div>

    <!-- Video Modal -->
    <VideoModal
      :is-open="isVideoModalOpen"
      :video-src="videoPresentation"
      @close="closeVideoModal"
    />
  </section>
</template>

<script setup>
import { ref, onMounted, onBeforeUnmount } from 'vue'
import { useMessages } from '~/composables/useMessages'
import VideoModal from '~/components/VideoModal.vue'
import gsap from 'gsap'
import { TextPlugin } from 'gsap/TextPlugin'
gsap.registerPlugin(TextPlugin)

import imgCardLanding from '~/assets/images/home/services/contract/card-landing-design.webp'
import videoMobileSrc from '~/assets/videos/presentationMobile.mp4'

const { messages } = useMessages()

const cardBgImage = imgCardLanding
const videoMobile = videoMobileSrc
const videoPresentation = '/videos/presentationComp.mp4'

// Video modal state
const isVideoModalOpen = ref(false)

const openVideoModal = () => {
  isVideoModalOpen.value = true
}

const closeVideoModal = () => {
  isVideoModalOpen.value = false
}

const cardVideo = ref(null)
let videoObserver = null

// Lazy-load: the card is hidden on phones and tablets, and what is not displayed
// never intersects, so only who gets to see the video downloads it
const playCardVideoOnSight = () => {
  if (!cardVideo.value) return

  videoObserver = new IntersectionObserver(
    ([entry]) => {
      if (entry.isIntersecting) {
        cardVideo.value?.play()?.catch(() => {})
      } else {
        cardVideo.value?.pause()
      }
    },
    // One screen ahead, so the video has a head start.
    { rootMargin: '0px 0px 100% 0px', threshold: 0.1 }
  )
  videoObserver.observe(cardVideo.value)
}

// Typewriter animation usando GSAP TextPlugin
const typewriterText = ref(null)
const words = ['Landing', 'Store', 'Web', 'Platform']
let typewriterTl = null

const typewriterAnimation = () => {
  if (!typewriterText.value) return

  typewriterTl = gsap.timeline({
    repeat: -1,
    repeatDelay: 0.5
  })

  words.forEach((word) => {
    // Escribir palabra (de izquierda a derecha)
    typewriterTl.to(typewriterText.value, {
      duration: word.length * 0.12,
      text: word,
      ease: 'none'
    })

    // Pausa con la palabra completa
    typewriterTl.to({}, { duration: 1 })

    // Borrar palabra de derecha a izquierda
    const proxy = { length: word.length }
    typewriterTl.to(proxy, {
      length: 0,
      duration: word.length * 0.08,
      ease: 'none',
      onUpdate() {
        const currentLength = Math.round(proxy.length)
        if (typewriterText.value) {
          typewriterText.value.textContent = word.substring(0, currentLength)
        }
      }
    })
  })
}

onMounted(() => {
  typewriterAnimation()
  playCardVideoOnSight()
})

onBeforeUnmount(() => {
  if (typewriterTl) {
    typewriterTl.kill()
    typewriterTl = null
  }
  videoObserver?.disconnect()
})
</script>

<style scoped>
.contract-section {
  position: relative;
}

/* Ensure text is readable on all screen sizes */
@media (max-width: 768px) {
  .contract-card {
    min-height: 600px;
  }
}

/* Blinking cursor animation using border */
.typewriter-cursor {
  border-right: 5px solid white;
  animation: blink 0.8s step-end infinite;
  padding-right: 2px;
}

@keyframes blink {
  0%, 100% {
    border-color: white;
  }
  50% {
    border-color: transparent;
  }
}
</style>
