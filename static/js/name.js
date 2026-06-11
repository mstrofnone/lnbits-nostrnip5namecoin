// nostrnip5namecoin – name detail
window.app = Vue.createApp({
  el: '#vue',
  mixins: [windowMixin],
  data() {
    return {
      nameData: window.name_data || {},
      identities: [],
      identityColumns: [
        { name: 'local_part', label: 'local_part', field: 'local_part' },
        { name: 'pubkey', label: 'pubkey', field: 'pubkey' },
        { name: 'years', label: 'years', field: 'years' },
        { name: 'status', label: 'status', field: 'status' },
        { name: 'txid', label: 'txid', field: 'txid' }
      ],
      onchain: null
    }
  },
  mounted() {
    this.loadIdentities()
  },
  methods: {
    async loadIdentities() {
      const r = await LNbits.api.request('GET', `/nostrnip5namecoin/api/v1/names/${this.nameData.id}/identities`, this.g.user.wallets[0].inkey)
      this.identities = r.data
    },
    async loadOnChain() {
      const r = await LNbits.api.request('GET', `/nostrnip5namecoin/api/v1/names/${this.nameData.id}/onchain`, this.g.user.wallets[0].inkey)
      this.onchain = r.data
      this.$q.notify({ message: this.onchain.info ? `name_show ok (height ${this.onchain.info.height})` : 'Name not found on-chain' })
    },
    async publish() {
      try {
        const r = await LNbits.api.request('POST', `/nostrnip5namecoin/api/v1/names/${this.nameData.id}/publish`, this.g.user.wallets[0].adminkey)
        this.$q.notify({ type: 'positive', message: `Published ${r.data.count} entries (txid ${r.data.txid?.slice(0, 10)}…)` })
        this.loadIdentities()
      } catch (e) {
        LNbits.utils.notifyApiError(e)
      }
    }
  }
})
