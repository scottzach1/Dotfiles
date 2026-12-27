-- File picker, file explorer, terminal, lazygit and smaller improvements.
return {
  'folke/snacks.nvim',
  priority = 1000,
  lazy = false,
  ---@type snacks.Config
  opts = {
    bigfile = { enabled = true }, -- Turns off slow features in huge files
    quickfile = { enabled = true }, -- Shows a file before the plugins load
    notifier = { enabled = true },
    input = { enabled = true },
    indent = { enabled = true },
    picker = { enabled = true },
    explorer = { enabled = true },
    terminal = { enabled = true },
    lazygit = { enabled = true },
  },
  keys = {
    { ';', function() Snacks.picker.files() end, desc = 'Find files' },
    -- Hides the built-in <C-o>, which jumps back
    { '<C-o>', function() Snacks.explorer() end, desc = 'File explorer' },

    { '<leader>ff', function() Snacks.picker.files() end, desc = 'Find files' },
    { '<leader>fg', function() Snacks.picker.grep() end, desc = 'Grep (live)' },
    { '<leader>fb', function() Snacks.picker.buffers() end, desc = 'Buffers' },
    { '<leader>fr', function() Snacks.picker.recent() end, desc = 'Recent files' },
    { '<leader>fh', function() Snacks.picker.help() end, desc = 'Help pages' },
    { '<leader>fw', function() Snacks.picker.grep_word() end, desc = 'Grep word under cursor', mode = { 'n', 'x' } },
    { '<leader>fk', function() Snacks.picker.keymaps() end, desc = 'Keymaps' },

    { '<leader>e', function() Snacks.explorer() end, desc = 'File explorer' },
    { '<C-/>', function() Snacks.terminal() end, desc = 'Toggle terminal', mode = { 'n', 't' } },
    { '<leader>gg', function() Snacks.lazygit() end, desc = 'Lazygit' },
  },
}
