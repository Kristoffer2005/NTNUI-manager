const MUTE_KEY = 'ntnui-soundtrack-muted';

export default {
  template: `
    <div class="flex items-center">
      <audio ref="track" hidden preload="none" :muted="muted" @ended="advance" @play="clearPlaybackRetry"></audio>
      <button type="button" :aria-label="muteLabel" :title="muteLabel" @click="toggleMute"
        class="inline-flex h-10 w-10 cursor-pointer items-center justify-center rounded-full border-0 bg-transparent p-0 text-white focus-visible:outline focus-visible:outline-2 focus-visible:outline-white">
        <q-icon :name="muted ? 'volume_off' : 'volume_up'" size="24px" aria-hidden="true"
          style="filter: drop-shadow(0 1px 2px rgba(0, 0, 0, .85))" />
      </button>
    </div>
  `,
  props: {
    tracks: Array,
  },
  data() {
    let muted = false;
    try {
      muted = window.localStorage.getItem(MUTE_KEY) === '1';
    } catch {
      // Playback controls still work when browser storage is unavailable.
    }
    return { trackIndex: 0, muted };
  },
  computed: {
    muteLabel() {
      return this.muted ? 'Slå på musikklyden' : 'Demp musikken';
    },
  },
  watch: {
    tracks: 'startPlaylist',
  },
  mounted() {
    this.startPlaylist();
  },
  beforeUnmount() {
    this.clearPlaybackRetry();
  },
  methods: {
    toggleMute() {
      const track = this.$refs.track;
      this.muted = !this.muted;
      track.muted = this.muted;
      try {
        window.localStorage.setItem(MUTE_KEY, this.muted ? '1' : '0');
      } catch {
        // Keep the current choice for this page when it cannot be stored.
      }
      if (track.paused) {
        this.startPlayback();
      }
    },
    startPlaylist() {
      this.trackIndex = 0;
      this.$refs.track.loop = this.tracks.length === 1;
      this.playTrack();
    },
    advance() {
      if (this.$refs.track.ended && this.tracks.length > 1) {
        this.trackIndex = (this.trackIndex + 1) % this.tracks.length;
        this.playTrack();
      }
    },
    playTrack() {
      this.clearPlaybackRetry();
      this.$refs.track.src = this.tracks[this.trackIndex];
      this.startPlayback();
    },
    startPlayback() {
      const track = this.$refs.track;
      const source = track.src;
      track.play().catch(error => {
        if (this.$refs.track !== track || track.src !== source) return;
        if (error.name === 'NotAllowedError') {
          document.addEventListener('click', this.retryAfterClick, true);
        } else if (error.name !== 'AbortError') {
          console.error('Kunne ikke spille musikken.', error);
        }
      });
    },
    retryAfterClick(event) {
      if (this.$refs.track.paused && !this.$el.contains(event.target)) {
        this.startPlayback();
      }
    },
    clearPlaybackRetry() {
      document.removeEventListener('click', this.retryAfterClick, true);
    },
  },
};
