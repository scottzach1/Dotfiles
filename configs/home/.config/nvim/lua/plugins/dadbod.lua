-- Runs SQL. Add a database with :DBUIAddConnection, or set $DATABASE_URL.
return {
  'kristijanhusak/vim-dadbod-ui',
  dependencies = {
    { 'tpope/vim-dadbod', lazy = true },
    { 'kristijanhusak/vim-dadbod-completion', ft = { 'sql', 'mysql', 'plsql' }, lazy = true },
  },
  cmd = { 'DBUI', 'DBUIToggle', 'DBUIAddConnection', 'DBUIFindBuffer' },
  init = function()
    vim.g.db_ui_use_nerd_fonts = 1
    vim.g.db_ui_show_database_icon = 1
  end,
  keys = {
    { '<leader>Db', '<cmd>DBUIToggle<cr>', desc = 'Toggle DB UI' },
    { '<leader>Da', '<cmd>DBUIAddConnection<cr>', desc = 'Add DB connection' },
    { '<leader>Df', '<cmd>DBUIFindBuffer<cr>', desc = 'Find DB buffer' },
  },
}
