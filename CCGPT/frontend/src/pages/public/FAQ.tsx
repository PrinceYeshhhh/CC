import React, { useState } from 'react';
import { Accordion, AccordionContent, AccordionItem, AccordionTrigger } from '@/components/ui/accordion';
import { Button } from '@/components/ui/button';
import { ContactSupportPopup } from '@/components/common/ContactSupportPopup';
import { ScheduleDemoPopup } from '@/components/common/ScheduleDemoPopup';

export function FAQ() {
  const [showContactSupport, setShowContactSupport] = useState(false);
  const [showScheduleDemo, setShowScheduleDemo] = useState(false);

  const faqs = [
    {
      question: 'How does CustomerCareGPT work?',
      answer: 'CustomerCareGPT uses advanced AI to analyze your uploaded documents and create an intelligent chatbot. Simply upload your FAQs, documentation, or knowledge base, and our AI will instantly train on your content. You then get an embeddable widget that can answer customer questions 24/7.'
    },
    {
      question: 'Is my data safe and secure?',
      answer: 'Yes, absolutely. We take security very seriously. All data is encrypted in transit and at rest. We are SOC 2 compliant and follow industry best practices for data protection. Your documents and customer conversations are never shared with third parties.'
    },
    {
      question: 'How much does it cost?',
      answer: 'We offer three plans: Starter ($29/month), Pro ($79/month), and Enterprise ($299/month). All plans include a 14-day free trial with no credit card required. You can upgrade, downgrade, or cancel at any time.'
    },
    {
      question: 'What file formats do you support?',
      answer: 'We support a wide variety of file formats including PDF, DOC, DOCX, TXT, MD, HTML, and more. You can upload FAQs, user manuals, product documentation, or any text-based content that you want your chatbot to learn from.'
    },
    {
      question: 'How accurate are the AI responses?',
      answer: 'Our AI is highly accurate when answering questions based on your uploaded content. The accuracy depends on the quality and comprehensiveness of your source material. The AI will only answer questions it can find information about in your documents, ensuring reliable responses.'
    },
    {
      question: 'Can I customize the chatbot appearance?',
      answer: 'Yes! You can customize the chatbot widget to match your brand, including colors, logo, welcome messages, and positioning. Pro and Enterprise plans offer more advanced customization options.'
    },
    {
      question: 'How do I integrate the chatbot into my website?',
      answer: 'Integration is simple - just copy and paste a single line of code into your website. No technical knowledge required. The chatbot widget will appear on your site and start answering customer questions immediately.'
    },
    {
      question: 'Do you offer analytics and reporting?',
      answer: 'Yes, all plans include a comprehensive analytics dashboard where you can track customer queries, response accuracy, popular questions, usage patterns, and more. This helps you optimize your customer support over time.'
    },
    {
      question: 'What kind of support do you provide?',
      answer: 'We provide email support for all plans, with priority support for Pro customers and dedicated support for Enterprise customers. We also have comprehensive documentation and video tutorials to help you get started.'
    },
    {
      question: 'Can I cancel my subscription anytime?',
      answer: 'Yes, you can cancel your subscription at any time with no penalties or long-term contracts. Your chatbot will continue working until the end of your current billing period, and you can always reactivate your account later.'
    }
  ];

  return (
    <div className="min-h-screen py-20 bg-gradient-to-br from-primary/10 via-background to-accent/10 dark:from-primary/20 dark:via-background dark:to-accent/5">
      <div className="max-w-4xl mx-auto px-4 sm:px-6 lg:px-8">
        <div className="text-center mb-16">
          <h1 className="text-4xl md:text-5xl font-bold text-foreground mb-6">
            Frequently Asked Questions
          </h1>
          <p className="text-lg md:text-xl text-muted-foreground">
            Everything you need to know about CustomerCareGPT
          </p>
        </div>

        <Accordion type="single" collapsible className="w-full space-y-4 mb-16">
          {faqs.map((faq, index) => (
            <AccordionItem key={index} value={`item-${index}`} className="border rounded-lg px-6 bg-card">
              <AccordionTrigger className="text-left font-semibold">
                {faq.question}
              </AccordionTrigger>
              <AccordionContent className="text-foreground dark:text-gray-300 text-base leading-relaxed">
                {faq.answer}
              </AccordionContent>
            </AccordionItem>
          ))}
        </Accordion>

        {/* Troubleshooting — Self-service, reduce support burden */}
        <div className="mb-16">
          <h2 className="text-2xl font-bold text-foreground mb-4">
            Troubleshooting
          </h2>
          <p className="text-muted-foreground mb-6">
            Common issues and how to fix them. Self-service first.
          </p>
          <Accordion type="single" collapsible className="w-full space-y-4">
            <AccordionItem value="trouble-widget" className="border rounded-lg px-6 bg-card">
              <AccordionTrigger className="text-left font-semibold">
                Widget not showing on my website
              </AccordionTrigger>
              <AccordionContent className="text-foreground dark:text-gray-300 text-base leading-relaxed space-y-2">
                <p>1. Make sure the embed script is pasted before the closing <code>&lt;/body&gt;</code> tag.</p>
                <p>2. Check that no other script is blocking the widget (ad blockers, strict CSP).</p>
                <p>3. Verify you have an active subscription or trial.</p>
                <p>4. Try a hard refresh (Ctrl+Shift+R) or incognito window.</p>
              </AccordionContent>
            </AccordionItem>
            <AccordionItem value="trouble-upload" className="border rounded-lg px-6 bg-card">
              <AccordionTrigger className="text-left font-semibold">
                Document upload stuck on &quot;Processing&quot;
              </AccordionTrigger>
              <AccordionContent className="text-foreground dark:text-gray-300 text-base leading-relaxed space-y-2">
                <p>1. Large files can take 1–2 minutes. Wait a bit longer.</p>
                <p>2. Supported formats: PDF, DOC, DOCX, TXT, MD. Max size varies by plan (typically 10–25MB).</p>
                <p>3. If it stays stuck &gt;5 min, try re-uploading or contact support with the file name.</p>
              </AccordionContent>
            </AccordionItem>
            <AccordionItem value="trouble-answers" className="border rounded-lg px-6 bg-card">
              <AccordionTrigger className="text-left font-semibold">
                Chatbot gives wrong or generic answers
              </AccordionTrigger>
              <AccordionContent className="text-foreground dark:text-gray-300 text-base leading-relaxed space-y-2">
                <p>1. Ensure your FAQ content is clear and in the uploaded documents.</p>
                <p>2. Add more specific FAQs for common questions.</p>
                <p>3. Check Analytics for &quot;knowledge gaps&quot;—questions not covered.</p>
                <p>4. Use plain language in your docs; avoid jargon the bot might not match.</p>
              </AccordionContent>
            </AccordionItem>
            <AccordionItem value="trouble-billing" className="border rounded-lg px-6 bg-card">
              <AccordionTrigger className="text-left font-semibold">
                Billing, cancel, or upgrade
              </AccordionTrigger>
              <AccordionContent className="text-foreground dark:text-gray-300 text-base leading-relaxed space-y-2">
                <p>1. Go to Dashboard → Billing.</p>
                <p>2. Use &quot;Manage Subscription&quot; to update payment, cancel, or upgrade via Stripe.</p>
                <p>3. Cancel anytime; access continues until the end of the billing period.</p>
              </AccordionContent>
            </AccordionItem>
          </Accordion>
        </div>

        <div className="text-center bg-muted/50 rounded-2xl p-8">
         <h2 className="text-2xl font-bold text-foreground mb-4">
            Still have questions?
          </h2>
          <p className="text-muted-foreground mb-6">
            Can't find the answer you're looking for? Please chat with our friendly team.
          </p>
          <div className="flex flex-col sm:flex-row gap-4 justify-center">
            <Button 
              onClick={() => setShowContactSupport(true)}
              className="px-6 py-3 w-full sm:w-auto bg-gradient-to-br from-[#4285F4] to-[#A142F4] text-white border-0 hover:brightness-110"
            >
              Contact Support
            </Button>
            <Button 
              onClick={() => setShowScheduleDemo(true)}
              variant="outline"
              className="px-6 py-3 w-full sm:w-auto"
            >
              Schedule a Demo
            </Button>
          </div>
        </div>
      </div>

      {/* Contact Support Popup */}
      <ContactSupportPopup
        isOpen={showContactSupport}
        onClose={() => setShowContactSupport(false)}
      />

      {/* Schedule Demo Popup */}
      <ScheduleDemoPopup
        isOpen={showScheduleDemo}
        onClose={() => setShowScheduleDemo(false)}
      />
    </div>
  );
}