// Stovo Toolchain - Base ESLint Flat Config for React & TypeScript
// Enforces TypeScript strictness, React Hook safety, and cognitive complexity prevention.

export default [
  {
    files: ['**/*.{ts,tsx,js,jsx}'],
    rules: {
      // TypeScript safety
      '@typescript-eslint/no-explicit-any': 'error',
      '@typescript-eslint/ban-ts-comment': 'error',
      '@typescript-eslint/no-unused-vars': [
        'warn',
        { argsIgnorePattern: '^_', varsIgnorePattern: '^_' }
      ],

      // React Best Practices & Hook invariants
      'react-hooks/rules-of-hooks': 'error',
      'react-hooks/exhaustive-deps': 'warn',

      // Cognitive Debt & Complexity control
      'max-depth': ['warn', 4],
      'max-lines-per-function': [
        'warn',
        { max: 120, skipComments: true, skipBlankLines: true }
      ],
      'no-duplicate-imports': 'error',
    },
  },
];
