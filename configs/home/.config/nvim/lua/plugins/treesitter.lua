-- Syntax highlighting.
return {
  'nvim-treesitter/nvim-treesitter',
  branch = 'main',
  lazy = false, -- This branch cannot load later
  build = ':TSUpdate',
  config = function()
    -- Has the highlighting for languages that Neovim does not know itself, such as C#
    vim.opt.rtp:prepend(vim.fn.stdpath('data') .. '/lazy/nvim-treesitter/runtime')

    require('nvim-treesitter').install({
      'c_sharp',
      'typescript', 'tsx', 'javascript',
      'python',
      'sql',
      'hcl', 'terraform',
      'lua', 'json', 'yaml', 'toml',
      'markdown', 'markdown_inline',
      'bash', 'dockerfile', 'html', 'css',
      'gitcommit', 'diff',
    })

    vim.api.nvim_create_autocmd('FileType', {
      callback = function(ev)
        pcall(vim.treesitter.start, ev.buf)
      end,
    })
  end,
}
