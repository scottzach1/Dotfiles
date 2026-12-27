-- Editor options.
local o = vim.o

o.number = true
o.relativenumber = true
o.mouse = 'a'
o.termguicolors = true

-- Always there, so that signs do not move the text
o.signcolumn = 'yes'

-- Search ignores case, unless you type a capital
o.ignorecase = true
o.smartcase = true
o.hlsearch = true

o.splitright = true
o.splitbelow = true

-- Lines to keep around the cursor
o.scrolloff = 6

-- Undo still works after a restart
o.undofile = true

-- Milliseconds before git signs update
o.updatetime = 250

-- Indentation, where a project has no .editorconfig
o.expandtab = true
o.shiftwidth = 2
o.tabstop = 2
o.softtabstop = 2

-- Folds follow the code, and start open
o.foldmethod = 'expr'
o.foldexpr = 'v:lua.vim.treesitter.foldexpr()'
o.foldlevelstart = 99

-- Show changes that other programs make to open files
o.autoread = true
vim.api.nvim_create_autocmd({ 'FocusGained', 'BufEnter', 'CursorHold' }, {
  callback = function()
    if vim.fn.mode() ~= 'c' and vim.fn.getcmdwintype() == '' then
      vim.cmd('checktime')
    end
  end,
})
