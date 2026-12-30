-- Installs the plugin manager, lazy.nvim, at the first start, and loads lua/plugins.
local lazypath = vim.fn.stdpath('data') .. '/lazy/lazy.nvim'
if not (vim.uv or vim.loop).fs_stat(lazypath) then
  local out = vim.fn.system({
    'git', 'clone', '--filter=blob:none', 'https://github.com/folke/lazy.nvim.git', lazypath,
  })
  if vim.v.shell_error == 0 then
    -- The version in lazy-lock.json, or it would change that file
    local lock = vim.fn.readfile(vim.fn.stdpath('config') .. '/lazy-lock.json')
    local commit = vim.json.decode(table.concat(lock))['lazy.nvim'].commit
    out = vim.fn.system({ 'git', '-C', lazypath, 'checkout', '--quiet', commit })
  end
  if vim.v.shell_error ~= 0 then
    vim.api.nvim_echo({
      { 'Failed to clone lazy.nvim:\n', 'ErrorMsg' },
      { out, 'WarningMsg' },
    }, true, {})
    vim.fn.getchar()
    os.exit(1)
  end
end
vim.opt.rtp:prepend(lazypath)

require('lazy').setup({
  spec = { { import = 'plugins' } },
  -- For the first start, while the plugins install
  install = { colorscheme = { 'dracula', 'habamax' } },
  -- lazy-lock.json has the versions. :Lazy update changes them
  checker = { enabled = false },
  change_detection = { notify = false },
})
