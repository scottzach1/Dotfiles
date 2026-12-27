-- C#. Needs the language server: dotnet tool install -g roslyn-language-server
return {
  'seblyng/roslyn.nvim',
  ft = 'cs',
  ---@module 'roslyn.config'
  ---@type RoslynNvimConfig
  opts = {},
}
