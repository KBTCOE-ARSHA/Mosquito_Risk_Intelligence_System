// Windows can reserve the entire 51xx range for virtual networking.
export const testPort = Number(process.env.PW_TEST_PORT ?? (process.platform === 'win32' ? 15187 : 5187));
if (!Number.isInteger(testPort) || testPort < 1 || testPort >= 65535) throw new Error('Invalid PW_TEST_PORT');
export const invalidKeyPort = testPort + 1;
