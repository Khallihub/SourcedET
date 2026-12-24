/** Where Chapa sends the payer, in the phone's browser. It does not claim that the payment worked:
 * only the server knows that, and the app shows it. */
export default function Paid() {
  const bot = process.env.NEXT_PUBLIC_APP_LINK;
  return (
    <main className="mx-auto flex min-h-dvh max-w-sm flex-col justify-center gap-4 p-6 text-center">
      <h1 className="font-display text-2xl font-extrabold">ወደ ዜና ፕላስ ይመለሱ</h1>
      <p>ክፍያዎ ሲረጋገጥ Premium በራሱ ይከፈታል።</p>
      <div lang="en">
        <p className="font-bold">Go back to Zena Plus</p>
        <p className="text-muted">Premium turns on by itself once your payment is confirmed.</p>
      </div>
      {bot && <a className="more-button flex items-center justify-center" href={bot}>Telegram</a>}
    </main>
  );
}
