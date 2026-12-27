-- Neovim 0.12 or newer. Options, keys and plugins are in lua/.

-- Before the plugins, because their keys use it.
vim.g.mapleader = ' '
vim.g.maplocalleader = ' '

require('config.options')
require('config.keymaps')
require('config.lazy')
