-- Follows the light/dark setting of the terminal: Catppuccin Latte by day, Dracula by night.
return {
  -- Actively maintained Lua port with first-class treesitter highlighting, unlike the old
  -- vimscript dracula/vim.
  { 'Mofiqul/dracula.nvim', lazy = true },
  {
    'catppuccin/nvim',
    name = 'catppuccin',
    lazy = false,
    priority = 1000,
    config = function()
      local function apply(light)
        local theme = light and 'catppuccin-latte' or 'dracula'
        if vim.g.colors_name == theme then
          return
        end
        -- Catppuccin loads its dark variant if 'background' is still dark. Without a current
        -- theme, setting it does not load the old one again.
        vim.g.colors_name = nil
        vim.o.background = light and 'light' or 'dark'
        vim.cmd.colorscheme(theme)
      end

      -- Neovim has already asked the terminal by now.
      apply(vim.o.background == 'light')

      -- When darkman switches, the terminal reports its new background colour (OSC 11). Neovim
      -- itself ignores that from here on, because the themes above set 'background'.
      vim.api.nvim_create_autocmd('TermResponse', {
        group = vim.api.nvim_create_augroup('follow_terminal_theme', {}),
        nested = true, -- so that plugins get the ColorScheme event
        callback = function(args)
          local r, g, b = args.data.sequence:match('^\027%]11;rgba?:(%x%x)%x*/(%x%x)%x*/(%x%x)')
          if r then
            local luma = 0.299 * tonumber(r, 16) + 0.587 * tonumber(g, 16) + 0.114 * tonumber(b, 16)
            apply(luma > 127)
          end
        end,
      })
    end,
  },
}
