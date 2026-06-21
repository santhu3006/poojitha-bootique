import Footer from "./Footer";
import Header from "./Header";

export default function SiteLayout({ children, headerAction, showWebsiteLink = false }) {
  return (
    <>
      <Header action={headerAction} showWebsiteLink={showWebsiteLink} />
      {children}
      <Footer />
    </>
  );
}
