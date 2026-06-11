// nostrnip5namecoin – admin page
window.app = Vue.createApp({
  el: '#vue',
  mixins: [windowMixin],
  data() {
    return {
      names: [],
      namesColumns: [
        { name: 'basename', label: 'Basename', field: 'basename', align: 'left' },
        { name: 'currency', label: 'Currency', field: 'currency' },
        { name: 'cost', label: 'Cost / yr', field: 'cost' },
        { name: 'wallet', label: 'Wallet', field: 'wallet' },
        { name: 'actions', label: '' }
      ],
      settings: {
        rpc_url: 'http://127.0.0.1:8336/',
        rpc_user: '',
        rpc_password: '',
        rpc_wallet: '',
        auto_publish: false,
        auto_publish_max_fee_sats: 0,
        publish_batch_seconds: 600
      },
      nameDialog: {
        show: false,
        data: { wallet_id: null, basename: '', currency: 'sats', cost: 0 }
      }
    }
  },
  mounted() {
    this.loadNames()
    this.loadSettings()
  },
  methods: {
    headers(invoiceKey = false) {
      const w = this.g.user.wallets[0]
      return { 'X-Api-Key': invoiceKey ? w.inkey : w.adminkey }
    },
    async loadNames() {
      const r = await LNbits.api.request('GET', '/nostrnip5namecoin/api/v1/names', this.g.user.wallets[0].inkey)
      this.names = r.data
    },
    async loadSettings() {
      const r = await LNbits.api.request('GET', '/nostrnip5namecoin/api/v1/settings', this.g.user.wallets[0].inkey)
      this.settings = Object.assign(this.settings, r.data)
    },
    async saveSettings() {
      try {
        await LNbits.api.request('PUT', '/nostrnip5namecoin/api/v1/settings', this.g.user.wallets[0].adminkey, this.settings)
        this.$q.notify({ type: 'positive', message: 'Settings saved' })
      } catch (e) {
        LNbits.utils.notifyApiError(e)
      }
    },
    openNameDialog() {
      this.nameDialog.data = { wallet_id: this.g.user.wallets[0].id, basename: '', currency: 'sats', cost: 0 }
      this.nameDialog.show = true
    },
    async createName() {
      try {
        await LNbits.api.request('POST', '/nostrnip5namecoin/api/v1/names', this.g.user.wallets[0].adminkey, this.nameDialog.data)
        this.loadNames()
      } catch (e) {
        LNbits.utils.notifyApiError(e)
      }
    }
  }
})
