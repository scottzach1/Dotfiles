-- Language servers. nvim-lspconfig only brings their default settings, which Neovim reads
-- itself. C# is in roslyn.lua.
return {
  'neovim/nvim-lspconfig',
  event = { 'BufReadPre', 'BufNewFile' },
  dependencies = { 'saghen/blink.cmp' },
  config = function()
    vim.diagnostic.config({
      virtual_text = { spacing = 2, prefix = '●' },
      severity_sort = true,
      float = { border = 'rounded', source = true },
      signs = {
        text = {
          [vim.diagnostic.severity.ERROR] = '',
          [vim.diagnostic.severity.WARN]  = '',
          [vim.diagnostic.severity.HINT]  = '',
          [vim.diagnostic.severity.INFO]  = '',
        },
      },
    })

    -- Tell every server what the completion can do
    vim.lsp.config('*', {
      capabilities = require('blink.cmp').get_lsp_capabilities(),
    })

    vim.lsp.config('lua_ls', {
      settings = {
        Lua = {
          workspace = { checkThirdParty = false },
          telemetry = { enable = false },
          diagnostics = { globals = { 'vim', 'Snacks' } },
        },
      },
    })

    vim.lsp.config('basedpyright', {
      settings = {
        basedpyright = {
          analysis = { typeCheckingMode = 'standard', autoImportCompletions = true },
        },
      },
    })

    -- basedpyright shows the documentation, and ruff the lint errors
    vim.lsp.config('ruff', {
      on_attach = function(client)
        client.server_capabilities.hoverProvider = false
      end,
    })

    vim.lsp.enable({ 'lua_ls', 'vtsls', 'basedpyright', 'ruff' })

    vim.api.nvim_create_autocmd('LspAttach', {
      callback = function(ev)
        local function map(keys, fn, desc)
          vim.keymap.set('n', keys, fn, { buffer = ev.buf, desc = 'LSP: ' .. desc })
        end
        map('gd', function() Snacks.picker.lsp_definitions() end, 'Definition')
        map('gr', function() Snacks.picker.lsp_references() end, 'References')
        map('gI', function() Snacks.picker.lsp_implementations() end, 'Implementation')
        map('gy', function() Snacks.picker.lsp_type_definitions() end, 'Type definition')
        map('<leader>ss', function() Snacks.picker.lsp_symbols() end, 'Document symbols')
        -- These fill the quickfix list, which <leader>xQ shows
        map('<leader>ci', vim.lsp.buf.incoming_calls, 'Incoming calls (callers)')
        map('<leader>co', vim.lsp.buf.outgoing_calls, 'Outgoing calls (callees)')
        map('K', vim.lsp.buf.hover, 'Hover')
        map('<leader>ca', vim.lsp.buf.code_action, 'Code action')
        map('<leader>rn', vim.lsp.buf.rename, 'Rename')
        map('<leader>ds', vim.diagnostic.open_float, 'Line diagnostics')
        map('<leader>th', function()
          vim.lsp.inlay_hint.enable(not vim.lsp.inlay_hint.is_enabled({ bufnr = ev.buf }), { bufnr = ev.buf })
        end, 'Toggle inlay hints')
      end,
    })
  end,
}
