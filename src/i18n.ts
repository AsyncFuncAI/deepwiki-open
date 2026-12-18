import { getRequestConfig } from 'next-intl/server';

// Define the list of supported locales
export const locales = ['en', 'ja', 'zh', 'zh-tw', 'es', 'kr', 'vi', 'pt-br', 'fr', 'ru', 'ar'];

export default getRequestConfig(async ({ locale }) => {
  // Use a default locale if the requested one isn't supported
  const safeLocale = locales.includes(locale as string) ? locale : 'en';

  return {
    locale: safeLocale as string,
    messages: (await import(`./messages/${safeLocale}.json`)).default
  };
});
